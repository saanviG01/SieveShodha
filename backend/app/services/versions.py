from uuid import uuid4

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from sqlalchemy import func, select

from app.common import fields, name, notify, own
from app.db import Audit, Check, Document, Job, Review, Source, Stage, Version, now
from app.storage import MIME, storage

from .fingerprint import fingerprint, sha
from .policy import settings

ACTIVE = ("Queued", "Processing")


def document(s, u, key):
    d = (
        own(s.query(Document), Document, u)
        .filter(Document.id == key)
        .with_for_update()
        .first()
    )
    if not d:
        raise HTTPException(404, "Document unavailable.")
    return d


def current(s, key, vid=None):
    q = s.query(Version).filter_by(document=key)
    v = (q.filter_by(id=vid) if vid else q.order_by(Version.number.desc())).first()
    if not v:
        raise HTTPException(404, "Version unavailable.")
    return v


def latest():
    return Version.number == func.coalesce(
        (
            select(func.max(Version.number))
            .where(Version.document == Document.id)
            .correlate(Document)
            .scalar_subquery()
        ),
        0,
    )


def audit(s, actor, v, action, j=None, outcome="Success"):
    s.add(
        Audit(
            actor=actor,
            target=v.document,
            version=v.id,
            job=j.id if j else None,
            resource="Document",
            action=action,
            description=f"v{v.number} · {action}",
            outcome=outcome,
        )
    )


def message(s, v, text, j=None):
    notify(
        s,
        s.get(Document, v.document).owner,
        f"{v.filename} · v{v.number} · {text}",
        v.document,
        j.id if j else None,
    )


def enqueue(s, v, actor, kind="Upload", snapshot=None):
    if s.query(Job).filter(Job.version == v.id, Job.status.in_(ACTIVE)).first():
        raise HTTPException(409, "Processing is already active.")
    opts = snapshot or settings(s)
    held = not opts["automatic"] and kind in ("Upload", "Restore", "Backfill")
    v.processing = "Queued"
    j = Job(
        version=v.id,
        requester=actor,
        kind=kind,
        settings=opts,
        stage="Awaiting start" if held else "Waiting",
    )
    s.add(j)
    s.flush()
    s.add(Stage(job=j.id, message=j.stage))
    audit(
        s,
        actor,
        v,
        "Processing retried" if kind == "Retry" else "Processing requested",
        j,
    )
    return j


def snapshot(s, d):
    source = s.get(Source, d.source) if d.source else None
    return jsonable_encoder(
        dict(
            source=dict(
                **fields(source),
                verified_by=name(s, source.verifier) if source.verifier else None,
            )
            if source
            else None,
            captured=now(),
            title=d.title,
            description=d.description,
            category=d.category,
            tags=d.tags,
        )
    )


def duplicate(s, owner, digest):
    return (
        s.query(Version)
        .join(Document)
        .filter(Document.owner == owner, Version.sha256 == digest)
        .order_by(Version.created.desc())
        .first()
    )


def append(
    s,
    d,
    actor,
    data,
    kind,
    filename,
    notes="",
    description="",
    restore=None,
    legacy=False,
    confirm=False,
):
    digest = sha(data) if data is not None else None
    opts = settings(s)
    if not legacy and not restore:
        match = duplicate(s, d.owner, digest)
        if match:
            if not confirm or opts["duplicates"] == "Block":
                s.rollback()
                audit(s, actor, match, "Duplicate document detected")
                message(s, match, "Exact file duplicate detected")
                s.commit()
                raise HTTPException(
                    409,
                    dict(
                        message="Exact duplicate detected.",
                        document=match.document,
                        allowed=opts["duplicates"] == "Confirm",
                    ),
                )
            audit(s, actor, match, "Duplicate document detected")
    n = (s.query(func.max(Version.number)).filter_by(document=d.id).scalar() or 0) + 1
    if not legacy:
        d.kind, d.filename, d.size, d.status, d.scan = (
            kind,
            filename,
            len(data),
            "Pending",
            "Not Scanned",
        )
    v = Version(
        document=d.id,
        number=n,
        storage_key=d.id if legacy else str(uuid4()),
        filename=filename,
        kind=kind,
        mime=MIME[kind],
        size=d.size,
        sha256=digest,
        fingerprinted=now() if digest else None,
        uploader=d.owner if legacy else actor,
        description=description,
        notes=notes,
        review=d.status,
        created=d.created if legacy else now(),
        restored=restore.id if restore else None,
        provenance=restore.provenance if restore else snapshot(s, d),
    )
    s.add(v)
    s.flush()
    if n > 1:
        from app.services.memory import supersede

        supersede(s, d, v, actor)
    if legacy:
        s.query(Review).filter_by(document=d.id, version=None).update({"version": v.id})
    if digest:
        j = enqueue(
            s,
            v,
            actor,
            "Backfill" if legacy else "Restore" if restore else "Upload",
            opts,
        )
        if not legacy:
            title = (
                "Document version restored"
                if restore
                else "Document version uploaded"
                if n > 1
                else "Document uploaded"
            )
            audit(s, actor, v, title, j)
            message(s, v, title, j)
            storage.put(v.storage_key, data)
    else:
        v.processing = "Failed"
        verify(s, v, None)
    try:
        s.commit()
    except Exception:
        if not legacy:
            storage.remove(v.storage_key)
        raise
    return v


def verify(s, v, actor):
    audit(s, actor, v, "Integrity check requested")
    computed = None
    try:
        with storage.path(v.storage_key).open("rb") as stream:
            computed = fingerprint(stream)
        result = (
            ("Match" if computed == v.sha256 else "Mismatch")
            if v.sha256
            else "Check Failed"
        )
    except FileNotFoundError:
        result = "File Missing"
    except OSError:
        result = "Check Failed"
    v.integrity = result
    if result != "Match":
        v.blocked = True
        from app.services.memory import block

        block(s, v, actor, "Integrity · " + result)
        message(s, v, result)
    check = Check(
        version=v.id, actor=actor, baseline=v.sha256, calculated=computed, result=result
    )
    s.add(check)
    audit(
        s,
        actor,
        v,
        "Integrity verification · " + result,
        outcome="Success" if result == "Match" else "Attention",
    )
    return check
