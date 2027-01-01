import os
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.catalog import published
from app.common import own
from app.db import Chunk, Document, Review, Source, User, Version, log
from app.memory_db import Event, Memory, Settings, Task
from app.storage import storage

from .embeddings import REV
from .fingerprint import fingerprint
from .versions import ACTIVE, current, document


class Policy(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_default=True)
    verified_source: bool = os.getenv("MEMORY_REQUIRE_VERIFIED_SOURCE", "false")
    automatic: bool = os.getenv("MEMORY_AUTO_GENERATE", "false")
    batch: int = Field(os.getenv("EMBEDDING_BATCH_SIZE", "16"), ge=1, le=32)
    retention_days: int = Field(90, ge=1, le=365)
    retries: int = Field(2, ge=0, le=4)
    top_k: int = Field(os.getenv("RETRIEVAL_DEFAULT_TOP_K", "10"), ge=1, le=50)
    minimum: float = Field(-1, ge=-1, le=1)
    similar: float = Field(0.85, ge=-1, le=1)
    mode: Literal["semantic", "keyword", "hybrid"] = "semantic"


def policy(s):
    row = s.query(Settings).order_by(Settings.created.desc()).first()
    return Policy(**(row.data if row else {}))


def eligibility(s, d, v, opts=None, scan=None):
    from .security.eligibility import decision
    from .security.registry import settings as scanner_settings

    c = published(s, v)
    reasons = []

    def deny(code, message):
        reasons.append(dict(code=code, message=message))

    if v.document != d.id or current(s, d.id).id != v.id:
        deny("SUPERSEDED", "Superseded version")
    if not s.get(User, d.owner).active:
        deny("DISABLED", "Owner disabled")
    if v.processing != "Completed":
        deny(
            "PROCESSING_FAILED"
            if v.processing in ("Failed", "Cancelled", "Partially Completed")
            else "PENDING_PROCESSING",
            "Processing · " + v.processing,
        )
    if v.review != "Approved" or d.status != "Approved":
        deny(
            "REJECTED" if v.review == "Rejected" else "PENDING_REVIEW",
            "Manual review · " + v.review,
        )
    if (
        not c
        or not c.characters
        or not c.chunks
        or s.query(Chunk).filter_by(content=c.id).count() != c.chunks
    ):
        deny("NO_CONTENT", "No complete extraction available")
    if v.blocked or v.integrity != "Match":
        deny(
            "INTEGRITY_BLOCKED" if v.blocked else "CHECK_REQUIRED",
            "Integrity · " + v.integrity,
        )
    try:
        with storage.path(v.storage_key).open("rb") as f:
            if fingerprint(f) != v.sha256:
                deny("INTEGRITY_MISMATCH", "File fingerprint mismatch")
    except OSError:
        deny("MISSING_FILE", "Private file unavailable")
    src = s.get(Source, d.source) if d.source else None
    if (opts or policy(s)).verified_source and not (
        src and src.verifier and src.owner == d.owner
    ):
        deny("SOURCE_REQUIRED", "Source verification required")
    if scanner_settings(s)["mode"] == "Enforce":
        for reason in (scan or decision(s, d, v))["reasons"]:
            deny("SECURITY", "Security scan - " + reason)
    return dict(
        eligible=not reasons, reasons=reasons, version=v.id, content=c.id if c else None
    )


def event(s, d, actor, action, m=None, j=None):
    s.add(
        Event(
            owner=d.owner,
            actor=actor,
            document=d.id,
            memory=m.id if m else None,
            job=j.id if j else None,
            action=action,
        )
    )
    log(s, s.get(User, actor) if actor else None, action, "Memory", m.id if m else d.id)


def enqueue(s, u, key, force=False, vid=None, chunk=None, kind="Knowledge Segment"):
    d = document(s, u, key)
    v = current(s, key, vid)
    opts = policy(s)
    check = eligibility(s, d, v, opts)
    from .firewall import Batch

    verdict = Batch(s, u, [d.id], maintenance=True).evaluate(
        d, v, "MEMORY_REGENERATE" if force else "MEMORY_CREATE", check=check
    )
    if check["eligible"] and verdict["enforced"] != "ALLOW":
        raise HTTPException(409, "Memory generation restricted by firewall.")
    if not check["eligible"]:
        raise HTTPException(409, dict(message=check["reasons"][0]["message"], **check))
    if (
        chunk
        and not s.query(Chunk).filter_by(content=check["content"], id=chunk).first()
    ):
        raise HTTPException(404, "Chunk unavailable")
    busy = s.query(Task).filter(Task.version == v.id, Task.status.in_(ACTIVE)).first()
    if busy:
        if busy.settings["chunk"] not in (None, chunk):
            raise HTTPException(409, "Another chunk is processing")
        return busy
    settings = dict(
        **opts.model_dump(),
        revision=REV,
        chunk=chunk,
        kind=kind,
        force=force,
        segmentation="wordpiece-v1",
    )
    if not force:
        prior = (
            s.query(Task)
            .filter_by(content=check["content"], status="Completed")
            .order_by(Task.created.desc())
            .all()
        )
        for j in prior:
            if j.settings["revision"] == REV and j.settings["chunk"] in (None, chunk):
                return j
    s.query(User).filter_by(id=d.owner).with_for_update().one()
    if (
        s.query(Task).filter(Task.owner == d.owner, Task.status.in_(ACTIVE)).count()
        >= 25
    ):
        raise HTTPException(429, "Wait for pending jobs to finish")
    j = Task(
        version=v.id,
        content=check["content"],
        owner=d.owner,
        requester=u.id,
        settings=settings,
    )
    s.add(j)
    s.flush()
    event(s, d, u.id, "Re-embedding queued" if force else "Generation queued", j=j)
    return j


def allowed(s, u, ops=None, *, key=None, version=None, document_id=None, source=None):
    from .firewall import restrict

    if ops is None:
        ops = (
            ("MEMORY_VIEW", "MEMORY_GRAPH_VIEW")
            if s.info.get("graph")
            else ("MEMORY_VIEW",)
        )
    q = owned_memories(s, u)
    for column, value in (
        (Memory.id, key),
        (Memory.version, version),
        (Memory.document, document_id),
        (Document.source, source),
    ):
        if value is not None:
            q = q.filter(column == value)
    return restrict(s, u, q, ops)


def owned_memories(s, u):
    return (
        own(s.query(Memory), Memory, u)
        .join(Document, Document.id == Memory.document)
        .filter(Document.owner == Memory.owner)
    )


def state(s, m, cache):
    if m.status == "Archived":
        return "Archived"
    if m.version not in cache:
        cache[m.version] = eligibility(
            s, s.get(Document, m.document), s.get(Version, m.version)
        )
    check = cache[m.version]
    if m.content != check["content"] or any(
        r["code"] == "SUPERSEDED" for r in check["reasons"]
    ):
        return "Superseded"
    return m.status if check["eligible"] else "Blocked"


def review_changed(s, d, v, u):
    if current(s, d.id).id != v.id:
        return
    event(s, d, u.id, "Review · " + v.review)
    if v.review != "Approved":
        for m in s.query(Memory).filter_by(version=v.id, status="Active"):
            m.status = "Blocked"
            event(s, d, u.id, "Blocked by review", m)
    else:
        automatic(s, d, v)


def provenance(s, d, v, c):
    r = (
        s.query(Review)
        .filter_by(version=v.id, status="Approved")
        .order_by(Review.created.desc())
        .first()
    )
    return dict(
        source=d.source,
        source_name=s.get(Source, d.source).name if d.source else None,
        review=r.id if r else None,
        title=d.title,
        filename=v.filename,
        version_number=v.number,
        sha256=v.sha256,
        category=d.category,
        first_page=c.first_page,
        last_page=c.last_page,
        first_section=c.first_section,
        last_section=c.last_section,
        heading=c.heading,
    )


def block(s, v, actor, reason):
    d = s.get(Document, v.document)
    for m in s.query(Memory).filter_by(version=v.id, status="Active"):
        m.status = "Blocked"
        event(s, d, actor, reason, m)


def automatic(s, d, v):
    if policy(s).automatic and eligibility(s, d, v)["eligible"]:
        try:
            enqueue(s, s.get(User, d.owner), d.id, vid=v.id)
        except HTTPException as exc:
            event(
                s, d, d.owner, "Automatic generation deferred · " + str(exc.status_code)
            )


def source_changed(s, src, u):
    for d in s.query(Document).filter_by(source=src.id):
        v = current(s, d.id)
        event(
            s,
            d,
            u.id,
            "Source verified" if src.verifier else "Source verification cleared",
        )
        from .security.eligibility import schedule

        schedule(s, d, v, "Source changed")
        if not src.verifier and policy(s).verified_source:
            block(s, v, u.id, "Source verification required")
        if src.verifier:
            automatic(s, d, v)


def supersede(s, d, v, actor):
    for m in s.query(Memory).filter(
        Memory.document == d.id,
        Memory.version != v.id,
        Memory.status.in_(["Active", "Inactive", "Blocked"]),
    ):
        m.status = "Superseded"
        event(s, d, actor, "New document version", m)
