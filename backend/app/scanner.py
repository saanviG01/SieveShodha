"""Session-scoped scanner API. Public projections omit paths, leases and input text."""

from datetime import date, timedelta
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query
from pydantic import Field
from sqlalchemy import func, text

from app.auth import DB, Admin, Me
from app.common import ID, Page, fields, get, name, notify, own, page
from app.db import Audit, Document, User, Version, log, now
from app.memory_db import Memory
from app.scanner_db import Finding, Result, Review, Rule, Run, Scan, Settings, Worker
from app.services.security.eligibility import (
    ACTIVE,
    CLOSED,
    candidates,
    decision,
    enqueue,
)
from app.services.security.registry import (
    LEVELS,
    Edit,
    Input,
    Options,
    revision,
    rules,
    settings,
)
from app.services.versions import current, document, latest

router = APIRouter(tags=["Security Scanner"])
root = "/scanner"


class Request(Input):
    document: ID
    version: ID | None = None
    memory: ID | None = None
    profile: Literal["Full", "Quick", "Targeted"] = "Full"
    selected: list[str] = Field(default_factory=list, max_length=10)


class Bulk(Input):
    targets: list[Request] = Field(min_length=1, max_length=25)


class Decision(Input):
    decision: Literal[
        "Open",
        "Under Review",
        "Confirmed",
        "False Positive",
        "Accepted Risk",
        "Resolved",
    ]
    reason: Literal[
        "Request specialist assessment",
        "Expected business content",
        "Educational example",
        "Approved exception",
        "Remediation verified",
        "Evidence confirmed",
        "Further evidence needed",
    ]


def scans(s, u):
    return own(s.query(Scan).join(Document, Document.id == Scan.document), Document, u)


def findings(s, u):
    return own(
        s.query(Finding)
        .join(Result, Result.id == Finding.result)
        .join(Scan, Scan.id == Result.job)
        .join(Document, Document.id == Scan.document),
        Document,
        u,
    )


def require(row):
    if not row:
        raise HTTPException(404, "Record unavailable")
    return row


def summary(s, j):
    d = s.get(Document, j.document)
    v = s.get(Version, j.version)
    result = s.query(Result).filter_by(job=j.id).first()
    return dict(
        **{
            k: getattr(j, k)
            for k in [
                "id",
                "document",
                "version",
                "memory",
                "batch",
                "profile",
                "trigger",
                "status",
                "progress",
                "stage",
                "attempts",
                "created",
                "started",
                "finished",
                "error",
                "revision",
            ]
        },
        title=d.title,
        number=v.number,
        current=current(s, d.id).id == v.id,
        by=name(s, j.requester) if j.requester else "System",
        result=fields(result) if result else None,
        count=s.query(Finding).filter_by(result=result.id).count() if result else None,
    )


def show(s, f):
    j = s.get(Scan, s.get(Result, f.result).job)
    d = s.get(Document, j.document)
    row = fields(f)
    row["points"] = s.get(Result, f.result).breakdown["points"].get(f.code, 0)
    other = s.get(Version, f.related) if f.related else None
    peer = s.get(Document, other.document) if other else None
    if (
        not peer
        or peer.owner != d.owner
        or peer.status == "Rejected"
        or other.blocked
        or other.id not in {v.id for v, _, _ in candidates(s, d)}
        or (f.code == "conflict" and peer.status != "Approved")
    ):
        row.update(
            related=None,
            location={
                k: v
                for k, v in f.location.items()
                if not k.startswith("other") and k != "number"
            },
        )
    else:
        row.update(peer=peer.title, peer_id=peer.id, peer_version=other.number)
    return dict(
        **row,
        document=d.id,
        doc=d.title,
        version=j.version,
        number=s.get(Version, j.version).number,
        memory=j.memory,
        scan=j.id,
        rule=j.config["rules"][f.code],
        source=d.source,
    )


def latest_ids(s):
    return (
        s.query(Scan.id)
        .distinct(Scan.target)
        .order_by(Scan.target, Scan.created.desc())
        .subquery()
    )


def live(q, s):
    from sqlalchemy import select

    return q.join(Version, Version.id == Scan.version).filter(
        latest(), Scan.id.in_(select(latest_ids(s).c.id))
    )


def distribution(q, col):
    return {str(k): n for k, n in q.with_entities(col, func.count()).group_by(col)}


@router.get(root + "/health")
def health(s: DB, u: Me) -> dict:
    q = scans(s, u)
    return {
        "online": bool(
            s.query(Worker)
            .filter(Worker.heartbeat > now() - timedelta(seconds=40))
            .first()
        ),
        "last": q.filter(Scan.status == "Completed")
        .with_entities(func.max(Scan.finished))
        .scalar(),
        "jobs": distribution(q, Scan.status),
    }


@router.get(root + "/statistics")
@router.get(root + "/overview")
def overview(s: DB, u: Me) -> dict:
    all_jobs = scans(s, u)
    q = live(all_jobs, s).filter(Scan.memory.is_(None))
    f = live(findings(s, u), s)
    active = f.filter(~Finding.status.in_(CLOSED))
    r = q.join(Result, Result.job == Scan.id)
    count = own(s.query(Document), Document, u).count()
    inspected = q.filter(Scan.status == "Completed").count()
    return {
        "health": health(s, u),
        "metrics": {
            "Documents inspected": inspected,
            "Awaiting completion": count - inspected,
            "Active scans": all_jobs.filter(Scan.status.in_(ACTIVE)).count(),
            "Open findings": active.count(),
            "Critical findings": active.filter(Finding.severity == "Critical").count(),
            "High or critical documents": r.filter(
                Result.level.in_(["High", "Critical"])
            ).count(),
            "Awaiting review": active.with_entities(Scan.document).distinct().count(),
            "Incomplete scans": q.filter(
                Scan.status.in_(["Failed", "Partial"])
            ).count(),
        },
        "charts": {
            "Severity": distribution(f, Finding.severity),
            "Detector": distribution(f, Finding.code),
            "Reviews": distribution(f, Finding.status),
            "Coverage": distribution(r, Result.coverage),
            "Risk": distribution(r, Result.level),
            "Activity · 14 days": dict(
                sorted(
                    distribution(
                        all_jobs.filter(Scan.created >= now() - timedelta(days=14)),
                        func.date(Scan.created),
                    ).items()
                )
            ),
        },
        "recent": [
            summary(s, j) for j in all_jobs.order_by(Scan.created.desc()).limit(5)
        ],
        "attention": [
            show(s, x) for x in active.order_by(Finding.created.desc()).limit(5)
        ],
        "incomplete": [
            summary(s, j)
            for j in q.filter(Scan.status.in_(["Failed", "Partial"])).limit(5)
        ],
    }


@router.get(root + "/detectors")
@router.get(root + "/rules")
def detectors(s: DB, u: Me) -> dict:
    opts = settings(s)
    rs = rules(s)
    return {
        "rules": rs,
        "required": opts["required"],
        "revision": revision(opts, rs),
        "mode": opts["mode"],
        "characters": opts["characters"],
    }


@router.get(root + "/rules/{code}/history")
def history(code: str, s: DB, u: Admin, p: int = Query(1, ge=1)) -> Page:
    return page(
        s.query(Rule).filter_by(code=code).order_by(Rule.revision.desc()), p, fields
    )


@router.patch(root + "/rules/{code}")
def update_rule(code: str, body: Edit, s: DB, u: Admin) -> dict:
    s.execute(text("select pg_advisory_xact_lock(541030)"))
    old = require(rules(s).get(code))
    row = Rule(
        code=code, author=u.id, revision=old["version"] + 1, data=body.model_dump()
    )
    s.add(row)
    s.flush()
    if settings(s)["notifications"]:
        notify(s, u.id, "Scanner rule changed. Review outdated scans before enforcement.")
    log(s, u, f"Rule changed · {code} v{row.revision}", "Scanner", row.id)
    s.commit()
    return fields(row)


@router.get(root + "/settings")
def options(s: DB, u: Admin) -> Options:
    return settings(s)


@router.get(root + "/settings/impact")
def impact(s: DB, u: Admin) -> dict:
    rows = s.query(Document, Version).join(Version).filter(latest())
    return {
        "total": rows.count(),
        "affected": sum(bool(decision(s, d, v)["reasons"]) for d, v in rows),
    }


@router.patch(root + "/settings")
def save(body: Options, s: DB, u: Admin) -> Options:
    old = settings(s)
    row = Settings(author=u.id, data=body.model_dump())
    s.add(row)
    s.flush()
    log(s, u, "Scanner settings changed", "Scanner", row.id)
    if body.notifications and revision(old, rules(s)) != revision(row.data, rules(s)):
        notify(s, u.id, "Scanner coverage changed. Rescan affected versions.")
    if old["mode"] != body.mode:
        log(
            s,
            u,
            "Enforcement changed · " + old["mode"] + " to " + body.mode,
            "Scanner",
            row.id,
        )
    s.commit()
    return body


def create(s, u, body, batch=None):
    d = document(s, u, body.document)
    m = get(s, Memory, body.memory, u) if body.memory else None
    v = current(s, d.id, body.version or (m.version if m else None))
    if body.profile == "Targeted":
        available = rules(s)
        if any(
            not available.get(code, {}).get("enabled")
            or not available[code]["available"]
            for code in body.selected
        ):
            raise HTTPException(422, "Select enabled and available checks")
    if m and (m.version != v.id or m.document != d.id or m.owner != d.owner):
        raise HTTPException(404, "Memory unavailable")
    return enqueue(
        s, d, v, u, body.profile, "Bulk" if batch else "Manual", body.selected, m, batch
    )


@router.post(root + "/scans", status_code=202)
def start(body: Request, s: DB, u: Me) -> dict:
    j = create(s, u, body)
    s.commit()
    return summary(s, j)


@router.post(root + "/bulk", status_code=202)
def bulk(body: Bulk, s: DB, u: Admin) -> dict:
    batch = str(uuid4())
    ids = [
        create(s, u, b, batch).id
        for b in sorted(body.targets, key=lambda x: x.document)
    ]
    for key in set(ids):
        s.add(
            Audit(
                actor=u.id,
                resource="Scanner",
                action="Batch member",
                target=batch,
                job=key,
                description="Authorized scan batch",
            )
        )
    s.commit()
    return {"batch": batch, "ids": ids}


@router.get(root + "/scans")
def listing(
    s: DB,
    u: Me,
    p: int = Query(1, ge=1),
    document: ID | None = None,
    version: ID | None = None,
    batch: ID | None = None,
    memory: ID | None = None,
    status: str = "",
    active: bool = False,
) -> Page:
    q = scans(s, u)
    for col, val in [
        (Scan.document, document),
        (Scan.version, version),
        (Scan.memory, memory),
        (Scan.status, status),
    ]:
        if val:
            q = q.filter(col == val)
    if batch:
        q = q.filter(
            Scan.id.in_(
                s.query(Audit.job).filter_by(
                    target=batch, resource="Scanner", action="Batch member"
                )
            )
        )
    if active:
        q = q.filter(Scan.status.in_(ACTIVE))
    return page(q.order_by(Scan.created.desc()), p, lambda j: summary(s, j))


@router.get(root + "/scans/{key}")
@router.get(root + "/scans/{key}/coverage")
def detail(key: ID, s: DB, u: Me) -> dict:
    j = require(scans(s, u).filter(Scan.id == key).first())
    row = summary(s, j)
    r = row["result"]
    return dict(
        **row,
        runs=[
            fields(x)
            for x in s.query(Run).filter_by(result=r["id"]).order_by(Run.created)
        ]
        if r
        else [],
        security=decision(
            s,
            s.get(Document, j.document),
            s.get(Version, j.version),
            s.get(Memory, j.memory) if j.memory else None,
        ),
    )


@router.get(root + "/scans/{key}/comparison")
def compare(key: ID, s: DB, u: Me, previous: ID | None = None) -> dict:
    j = require(scans(s, u).filter(Scan.id == key).first())
    q = scans(s, u).filter(
        Scan.target == j.target,
        Scan.created < j.created,
        Scan.status.in_(["Completed", "Partial"]),
    )
    if previous:
        q = q.filter(Scan.id == previous)
    prior = q.order_by(Scan.created.desc()).first()
    if not prior:
        return {}

    def data(job):
        r = require(s.query(Result).filter_by(job=job.id).first())
        return {f.fingerprint: f for f in s.query(Finding).filter_by(result=r.id)}, [
            x.code for x in s.query(Run).filter_by(result=r.id, status="Completed")
        ]

    a, old = data(prior)
    b, new = data(j)
    return {
        "previous": prior.id,
        "revision": prior.revision,
        "previous_checks": old,
        "current_checks": new,
        "added": [b[k].title for k in b.keys() - a.keys()],
        "absent": [a[k].title for k in a.keys() - b.keys() if a[k].code in new],
        "unchecked": [a[k].title for k in a.keys() - b.keys() if a[k].code not in new],
        "changed": [
            a[k].title for k in a.keys() & b.keys() if a[k].severity != b[k].severity
        ],
        "unchanged": sum(a[k].severity == b[k].severity for k in a.keys() & b.keys()),
    }


@router.post(root + "/scans/{key}/{action}")
def change(key: ID, action: Literal["retry", "rescan", "cancel"], s: DB, u: Me) -> dict:
    j = require(scans(s, u).filter(Scan.id == key).with_for_update(of=Scan).first())
    if action == "cancel":
        if j.status not in ACTIVE:
            raise HTTPException(409, "Scan already stopped")
        j.status = j.stage = "Cancelled"
        j.finished = now()
        j.lease = None
        log(s, u, "Scan cancelled", "Scanner", j.id)
    else:
        if j.status in ACTIVE or (
            action == "retry" and j.status not in ("Failed", "Partial", "Cancelled")
        ):
            raise HTTPException(409, "Action unavailable")
        j = enqueue(
            s,
            s.get(Document, j.document),
            s.get(Version, j.version),
            u,
            j.profile,
            action.title(),
            j.config["codes"],
            s.get(Memory, j.memory) if j.memory else None,
            force=True,
        )
    s.commit()
    return summary(s, j)


@router.get(root + "/findings")
def search(
    s: DB,
    u: Me,
    p: int = Query(1, ge=1),
    q: str = Query("", max_length=120),
    scan: ID | None = None,
    document: ID | None = None,
    source: ID | None = None,
    version: ID | None = None,
    code: str = "",
    status: str = "",
    severity: str = "",
    profile: str = "",
    start: date | None = None,
    end: date | None = None,
    current_only: bool = False,
    sort: Literal["Recent", "Severity", "Unresolved", "Document"] = "Recent",
) -> Page:
    query = findings(s, u)
    if current_only:
        query = live(query, s)
    for col, val in [
        (Finding.severity, severity),
        (Scan.id, scan),
        (Document.id, document),
        (Document.source, source),
        (Scan.version, version),
        (Finding.code, code),
        (Finding.status, status),
        (Scan.profile, profile),
    ]:
        if val:
            query = query.filter(col == val)
    if q:
        query = query.filter(
            Finding.title.icontains(q, autoescape=True)
            | Document.title.icontains(q, autoescape=True)
        )
    if start:
        query = query.filter(Finding.created >= start)
    if end and end < date.max:
        query = query.filter(Finding.created < end + timedelta(days=1))
    if sort == "Unresolved":
        query = query.filter(~Finding.status.in_(CLOSED)).order_by(Finding.created)
    if sort == "Document":
        query = query.order_by(Document.title)
    if sort == "Severity":
        from sqlalchemy import case

        query = query.order_by(
            case({x: i for i, x in enumerate(LEVELS)}, value=Finding.severity).desc()
        )
    return page(
        query.order_by(Finding.created.desc(), Finding.id), p, lambda f: show(s, f)
    )


@router.get(root + "/findings/{key}")
@router.get(root + "/findings/{key}/reviews")
def finding(key: ID, s: DB, u: Me) -> dict:
    f = require(findings(s, u).filter(Finding.id == key).first())
    return dict(
        **show(s, f),
        reviews=[
            dict(**fields(r), by=name(s, r.reviewer))
            for r in s.query(Review)
            .filter_by(finding=key)
            .order_by(Review.created.desc())
        ],
    )


@router.post(root + "/findings/{key}/review")
def review(key: ID, body: Decision, s: DB, u: Me) -> dict:
    f = require(
        findings(s, u).filter(Finding.id == key).with_for_update(of=Finding).first()
    )
    if not u.admin and (
        body.decision != "Under Review"
        or f.status not in ("Open", "Under Review")
        or body.reason != "Request specialist assessment"
    ):
        raise HTTPException(403, "Reviewer permission required")
    if f.status == body.decision:
        raise HTTPException(409, "Already in this state")
    j = s.get(Scan, s.get(Result, f.result).job)
    d, v = s.get(Document, j.document), s.get(Version, j.version)
    before = decision(s, d, v)
    s.add(
        Review(
            finding=key,
            reviewer=u.id,
            previous=f.status,
            decision=body.decision,
            reason=body.reason,
            fingerprint=f.fingerprint,
        )
    )
    log(s, u, "Finding reviewed · " + f.status + " to " + body.decision, "Scanner", key)
    f.status = body.decision
    s.flush()
    after = decision(s, d, v)
    if settings(s)["notifications"]:
        recipients = (
            [d.owner]
            if u.admin
            else [x for (x,) in s.query(User.id).filter_by(admin=True, active=True)]
        )
        for uid in recipients:
            notify(s, uid, "Security review · " + body.decision, d.id)
    if before["allowed"] != after["allowed"]:
        log(s, u, "Security eligibility changed", "Scanner", d.id)
        if settings(s)["notifications"]:
            notify(s, d.owner, "Security eligibility changed", d.id)
        if after["allowed"]:
            from app.services.memory import automatic

            automatic(s, d, v)
    s.commit()
    return show(s, f)


@router.get("/documents/{key}/security")
def security(key: ID, s: DB, u: Me, vid: ID | None = None) -> dict:
    d = get(s, Document, key, u)
    v = current(s, key, vid)
    return decision(s, d, v)


@router.get("/memories/{key}/security")
def memory_security(key: ID, s: DB, u: Me) -> dict:
    m = get(s, Memory, key, u)
    d = get(s, Document, m.document, u)
    v = current(s, d.id, m.version)
    return dict(**decision(s, d, v), direct=decision(s, d, v, m))


@router.get(root + "/rules/{code}")
def rule_detail(code: str, s: DB, u: Me) -> dict:
    return require(rules(s).get(code))


@router.get(root + "/bulk/{key}")
def batch_detail(key: ID, s: DB, u: Admin, p: int = Query(1, ge=1)) -> Page:
    return listing(s, u, p, batch=key)


@router.get(root + "/scans/{key}/findings")
def scan_findings(key: ID, s: DB, u: Me, p: int = Query(1, ge=1)) -> Page:
    require(scans(s, u).filter(Scan.id == key).first())
    return search(s, u, p, q="", scan=key)


@router.get("/documents/{key}/scans")
def document_history(key: ID, s: DB, u: Me, p: int = Query(1, ge=1)) -> Page:
    get(s, Document, key, u)
    return listing(s, u, p, document=key)


@router.post("/documents/{key}/scan", status_code=202)
def scan_document(key: ID, s: DB, u: Me, vid: ID | None = None) -> dict:
    return start(Request(document=key, version=vid), s, u)


@router.post("/memories/{key}/scan", status_code=202)
def scan_memory(key: ID, s: DB, u: Me) -> dict:
    m = get(s, Memory, key, u)
    return start(Request(document=m.document, memory=m.id), s, u)
