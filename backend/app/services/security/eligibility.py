"""One decision for generation, retrieval, read-time checks and impact previews."""

from fastapi import HTTPException
from sqlalchemy import func

from app.catalog import published
from app.db import Content, Document, Source, Version, log, now
from app.memory_db import Memory
from app.scanner_db import Finding, Result, Run, Scan
from app.services.versions import current, latest

from .registry import LEVELS, QUICK, digest, revision, rules, settings

ACTIVE = ("Queued", "Running")
CLOSED = ("False Positive", "Accepted Risk", "Resolved")


def candidates(s, d):
    from app.services.memory import policy

    query = (
        s.query(Version, Content, Document)
        .select_from(Version)
        .join(Document, Document.id == Version.document)
        .join(Content, Content.version == Version.id)
        .filter(
            Document.owner == d.owner,
            Document.id != d.id,
            latest(),
            Content.active,
            Version.blocked.is_(False),
            Version.processing == "Completed",
            Version.integrity == "Match",
            Document.status != "Rejected",
        )
    )
    if settings(s)["verified"] or policy(s).verified_source:
        query = query.join(Source, Source.id == Document.source).filter(
            Source.owner == Document.owner, Source.verifier.is_not(None)
        )
    return query.order_by(Content.created.desc(), Version.id).limit(40)


def inputs(s, d, v, m=None):
    c = published(s, v)
    src = s.get(Source, d.source) if d.source else None
    peers = [
        (
            p.id,
            a.id,
            a.normalized_sha256,
            b.status,
            str(s.get(Source, b.source).updated) if b.source else None,
            b.category,
            str(b.source),
            str(b.tags),
        )
        for p, a, b in candidates(s, d)
    ]
    return {
        "version": v.id,
        "file": v.sha256,
        "extraction": c.id if c else None,
        "normalized": c.normalized_sha256 if c else None,
        "raw": c.raw_sha256 if c else None,
        "processing": v.processing,
        "integrity": v.integrity,
        "blocked": v.blocked,
        "source": d.source,
        "verified": bool(src and src.owner == d.owner and src.verifier),
        "source_revision": str(src.updated) if src else None,
        "category": d.category,
        "scope": digest(d.tags),
        "memory": m.id if m else None,
        "digest": m.digest if m else (c.normalized_sha256 if c else None),
        "dataset": digest(peers),
        "scanner": "1",
    }


def last(s, target):
    return s.query(Scan).filter_by(target=target).order_by(Scan.created.desc()).first()


def enqueue(
    s,
    d,
    v,
    actor=None,
    profile=None,
    trigger="Manual",
    selected=None,
    m=None,
    batch=None,
    force=False,
):
    opts = settings(s)
    rs = rules(s)
    profile = profile or opts["profile"]
    codes = (
        selected
        if profile == "Targeted"
        else (QUICK if profile == "Quick" else list(rs))
    )
    if not codes or set(codes) - rs.keys():
        raise HTTPException(422, "Choose supported detectors.")
    target = m.id if m else v.id
    s.query(Version).filter_by(id=v.id).with_for_update().one()
    snap = inputs(s, d, v, m)
    rev = revision(opts, rs)
    signature = digest(snap)
    old = last(s, target)
    if old:
        same = old.signature == signature and old.revision == rev
        if old.status in ACTIVE:
            if same:
                if actor and (
                    old.profile != profile or set(old.config["codes"]) != set(codes)
                ):
                    raise HTTPException(409, "Another scan is active for this target.")
                return old
            old.status = old.stage = "Superseded"
            old.lease = None
            log(s, actor, "Scan superseded", "Scanner", old.id)

            old.finished = now()
            s.flush()
        elif (
            same
            and not force
            and old.status == "Completed"
            and old.profile == profile
            and set(old.config["codes"]) == set(codes)
        ):
            return old
    if (
        actor
        and s.query(Scan)
        .filter(Scan.requester == actor.id, Scan.status.in_(ACTIVE))
        .count()
        >= 25
    ):
        raise HTTPException(429, "Wait for pending scans to finish")
    j = Scan(
        document=d.id,
        version=v.id,
        memory=m.id if m else None,
        target=target,
        profile=profile,
        trigger=trigger,
        requester=actor.id if actor else None,
        batch=batch,
        signature=signature,
        revision=rev,
        config={
            "settings": opts,
            "rules": rs,
            "codes": list(dict.fromkeys(codes)),
            "current": current(s, d.id).id,
        },
    )
    s.add(j)
    s.flush()
    if opts["mode"] == "Enforce" and old and old.status == "Completed":
        log(s, actor, "Security reevaluation pending", "Scanner", d.id)
    log(s, actor, "Scan requested", "Scanner", j.id)
    return j


def schedule(s, d, v, trigger="Automatic"):
    if settings(s)["automatic"] and published(s, v):
        return enqueue(s, d, v, trigger=trigger)


def decision(s, d, v, m=None):
    opts = settings(s)
    rs = rules(s)
    j = last(s, m.id if m else v.id)
    snap = inputs(s, d, v, m)
    reasons = []
    result = s.query(Result).filter_by(job=j.id).first() if j else None
    fresh = bool(
        j
        and j.revision == revision(opts, rs)
        and j.signature == digest(snap)
        and current(s, d.id).id == v.id
    )
    status = j.status if j else "Not Scanned"
    if j and not fresh and status not in ACTIVE:
        status = "Outdated"
    if not fresh or j.status != "Completed" or not result:
        reasons.append(status)
    counts = {}
    unresolved = {}
    pending = 0
    if result:
        done = {
            r.code for r in s.query(Run).filter_by(result=result.id, status="Completed")
        }
        if not set(opts["required"]) <= done:
            reasons.append("Required checks missing")
        for severity, state, n in (
            s.query(Finding.severity, Finding.status, func.count())
            .filter_by(result=result.id)
            .group_by(Finding.severity, Finding.status)
        ):
            counts[severity] = counts.get(severity, 0) + n
            if state not in CLOSED:
                unresolved[severity] = unresolved.get(severity, 0) + n
            if state not in CLOSED and LEVELS.index(severity) >= LEVELS.index(
                opts["threshold"]
            ):
                pending += n
        if pending:
            reasons.append("Review required")
        if status == "Completed":
            status = "Review required" if pending else result.verdict
    if opts["mode"] == "Enforce" and fresh and snap["extraction"]:
        from app.services.fingerprint import sha

        c = s.get(Content, snap["extraction"])
        if (
            sha(c.normalized) != snap["normalized"]
            or sha(c.raw) != snap["raw"]
            or (m and sha(m.body) != snap["digest"])
        ):
            fresh = False
            status = "Outdated"
            reasons.append("Content fingerprint changed")
    if snap["blocked"] or snap["integrity"] != "Match":
        reasons.append("Integrity restriction")
    if opts["verified"] and not snap["verified"]:
        reasons.append("Verified source required")
    if d.category in opts["restricted"]:
        reasons.append("Restricted category")
    if not m:
        direct = (
            s.query(Scan.memory)
            .join(Memory, Memory.id == Scan.memory)
            .filter(
                Scan.version == v.id,
                Memory.content == snap["extraction"],
                Memory.status == "Active",
            )
            .distinct()
        )
        for (mid,) in direct:
            if decision(s, d, v, s.get(Memory, mid))["reasons"]:
                reasons.append("Direct memory check requires attention")
                break
    return {
        "mode": opts["mode"],
        "status": status,
        "scan": j.id if j else None,
        "fresh": fresh,
        "reasons": reasons,
        "allowed": not snap["blocked"]
        and snap["integrity"] == "Match"
        and (opts["mode"] == "Monitor" or not reasons),
        "score": result.score if result else None,
        "coverage": result.coverage if result else None,
        "completed": j.finished if j else None,
        "counts": counts,
        "pending": pending,
        "unresolved": unresolved,
    }
