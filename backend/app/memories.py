from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, text

from app.auth import DB, Admin, Me, limit
from app.common import ID, fields, get, name, notify, own, page
from app.db import Document, Version, log, now
from app.memory_db import (
    Event,
    Generation,
    Memory,
    Model,
    Relationship,
    Result,
    Retrieval,
    Settings,
    Task,
)
from app.services.embeddings import CACHE, MODEL, REV
from app.services.memory import (
    Policy,
    allowed,
    current,
    document,
    eligibility,
    enqueue,
    event,
    policy,
    state,
)
from app.services.retrieval import Filters, Search, describe, filtered, retrieve

router = APIRouter()
Page = Query(1, ge=1, le=100000)
Kind = Literal["Knowledge Segment", "Document Memory", "Reference Memory"]


def find(s, u, key):
    m = allowed(s, u, key=key).first()
    if not m:
        raise HTTPException(404, "Memory unavailable")
    return m


def job(s, j):
    v = s.get(Version, j.version)
    data = fields(j)
    data.pop("lease")
    return dict(
        **data,
        document=v.document,
        filename=v.filename,
        number=v.number,
        by=name(s, j.requester),
    )


@router.get("/documents/{key}/memory-eligibility")
@router.get("/documents/{key}/embedding-status")
def check(key: ID, s: DB, u: Me, vid: ID = None):
    d = get(s, Document, key, u)
    v = current(s, key, vid)
    j = (
        s.query(Task)
        .filter_by(version=v.id, owner=d.owner)
        .order_by(Task.created.desc())
        .first()
    )
    from .services.firewall import Batch

    check = eligibility(s, d, v)
    verdict = Batch(s, u, [d.id], maintenance=True).evaluate(
        d, v, "MEMORY_CREATE", record=False, check=check
    )
    if check["eligible"] and verdict["enforced"] != "ALLOW":
        check.update(
            eligible=False,
            reasons=[
                dict(code="FIREWALL", message="Memory creation restricted by firewall.")
            ],
        )
    return dict(
        **check,
        job=job(s, j) if j else None,
        count=allowed(s, u, version=v.id).count(),
    )


@router.post("/documents/{key}/generate-memory")
def generate(
    key: ID,
    s: DB,
    u: Me,
    vid: ID = None,
    chunk: ID = None,
    kind: Kind = "Knowledge Segment",
):
    j = enqueue(s, u, key, False, vid, chunk, kind)
    s.commit()
    return job(s, j)


@router.post("/documents/{key}/regenerate-embeddings")
def regenerate(key: ID, s: DB, u: Me):
    j = enqueue(s, u, key, True)
    s.commit()
    return job(s, j)


@router.get("/memory-documents")
def choices(s: DB, u: Me):
    from .db import Source

    docs = filtered(s, u, Filters()).with_entities(Memory.document)
    rows = (
        own(s.query(Document), Document, u)
        .filter(Document.id.in_(docs))
        .order_by(Document.title)
    )
    return dict(
        total=rows.count(),
        sources=[
            dict(id=x.id, name=x.name)
            for x in s.query(Source).filter(
                Source.id.in_(rows.with_entities(Document.source))
            )
        ],
        items=[dict(id=d.id, title=d.title) for d in rows.limit(1000)],
    )


@router.get("/memories")
@router.get("/documents/{document_id}/memories")
def library(
    s: DB,
    u: Me,
    document_id: ID = None,
    p: int = Page,
    status: str = "",
    q: str = Query("", max_length=120),
    source: ID = None,
):
    rows = allowed(s, u, document_id=document_id, source=source)
    if q:
        rows = rows.filter(
            Document.title.icontains(q, autoescape=True)
            | Memory.body.icontains(q, autoescape=True)
        )
    cache = {}
    if status:
        ids = [m.id for m in rows if state(s, m, cache) == status]
        rows = rows.filter(Memory.id.in_(ids))
    return page(
        rows.order_by(Memory.created.desc(), Memory.position, Memory.segment),
        p,
        lambda m: describe(s, m, cache),
    )


@router.get("/memories/{key}")
@router.get("/memory-graph/nodes/{key}")
def details(key: ID, s: DB, u: Me):
    m = find(s, u, key)
    g = s.query(Generation).filter_by(memory=m.id, active=True).one()
    details = describe(s, m, {}, True)
    log(s, u, "Memory details viewed", "Memory", key)
    s.commit()
    return dict(
        **details,
        model=s.get(Model, g.model).info,
        configuration=s.get(Task, g.job).settings,
        eligibility=eligibility(
            s, s.get(Document, m.document), s.get(Version, m.version)
        ),
    )


@router.get("/memories/{key}/versions")
def versions(key: ID, s: DB, u: Me):
    m = find(s, u, key)
    return [
        dict(
            id=g.id,
            number=g.number,
            created=g.created,
            job=g.job,
            active=g.active,
            model=s.get(Model, g.model).info,
        )
        for g in s.query(Generation)
        .filter_by(memory=m.id)
        .order_by(Generation.number.desc())
    ]


@router.get("/memories/{key}/versions/compare")
def compare(key: ID, left: ID, right: ID, s: DB, u: Me):
    m = find(s, u, key)
    pair = []
    for vid in (left, right):
        g = s.query(Generation).filter_by(id=vid, memory=m.id).first()
        if not g:
            raise HTTPException(404, "Version unavailable")
        pair.append(
            dict(
                id=g.id,
                number=g.number,
                revision=s.get(Model, g.model).revision,
                configuration=s.get(Task, g.job).settings,
                created=g.created,
            )
        )
    return dict(versions=pair, content_hash=m.digest, document_version=m.version)


@router.get("/memory-graph")
@router.get("/memory-graph/nodes/{key}/neighbors")
@router.get("/memories/{key}/relationships")
@router.get("/memories/{key}/similar")
def graph(
    s: DB,
    u: Me,
    key: ID = None,
    document_id: ID = None,
    relation: str = "",
    size: int = Query(12, ge=1, le=50),
):
    q = allowed(s, u, document_id=document_id)
    m = (
        q.filter(Memory.id == key).first()
        if key
        else q.order_by(Memory.created.desc()).first()
    )
    if key and not m:
        raise HTTPException(404, "Memory unavailable")
    if not m:
        return dict(nodes=[], edges=[])
    cache = {}
    nodes = {}
    edges = []

    def add(idx, label, kind, link=None, edge=None):
        if edge and relation and edge != relation:
            return
        nodes[idx] = dict(id=idx, label=label[:70], kind=kind, link=link)
        if edge:
            edges.append(dict(source=m.id, target=idx, label=edge))

    def label(r):
        display = s.info["firewall_display"][(r.version, r.kind)]
        scan = display["scanner"]
        level = display["classification"]
        return (
            f"{level} / {scan} / {r.position}.{r.segment + 1} · {r.provenance['title']}"
        )

    add(m.id, label(m), "Memory", "/memories/" + m.id)
    link = "/documents/" + m.document
    add(m.document, m.provenance["title"], "Document", link, "Document")
    add(
        m.version,
        "Version " + str(m.provenance["version_number"]),
        "Version",
        link + "?vid=" + m.version,
        "Version",
    )
    add(
        m.chunk,
        "Chunk " + str(m.position),
        "Chunk",
        link + "?tab=Document+Chunks&vid=" + m.version,
        "Chunk",
    )
    if m.provenance["source"]:
        add(
            m.provenance["source"],
            m.provenance["source_name"],
            "Source",
            "/knowledge-sources",
            "Source",
        )
    neighbors = (
        q.filter(Memory.document == m.document, Memory.id != m.id)
        .order_by(func.abs(Memory.start - m.start))
        .limit(size)
    )
    for r in neighbors:
        rel = (
            "Earlier or later version"
            if r.version != m.version
            else "Same chunk"
            if r.chunk == m.chunk
            else "Same document"
        )
        add(r.id, label(r), "Memory", "/memories/" + r.id, rel)
    scores = []
    if state(s, m, cache) == "Active":
        g = (
            s.query(Generation)
            .join(Model, Model.id == Generation.model)
            .filter(Generation.memory == m.id, Generation.active, Model.revision == REV)
            .first()
        )
        if g:
            dist = Generation.vector.cosine_distance(g.vector)
            candidates = filtered(
                s, u, Filters(document_ids=[document_id] if document_id else [])
            ).filter(Memory.id != m.id, Memory.owner == m.owner)
            from sqlalchemy import case

            decisions = s.query(Relationship).filter(
                (Relationship.first_id == m.id) | (Relationship.second_id == m.id)
            )
            partner = case(
                (Relationship.first_id == m.id, Relationship.second_id),
                else_=Relationship.first_id,
            )
            decided = decisions.with_entities(partner)
            for other, score, decision in (
                candidates.join(
                    Relationship,
                    (
                        (Relationship.first_id == m.id)
                        & (Relationship.second_id == Memory.id)
                    )
                    | (
                        (Relationship.second_id == m.id)
                        & (Relationship.first_id == Memory.id)
                    ),
                )
                .add_columns(1 - dist, Relationship.decision)
                .filter(
                    Relationship.decision
                    == (
                        "Dismissed"
                        if relation == "Dismissed relationship"
                        else "Confirmed"
                    )
                )
                .order_by(Relationship.updated.desc())
                .limit(size)
            ):
                rel = decision + " relationship"
                if decision == "Dismissed" and relation != rel:
                    continue
                if relation and relation != rel:
                    continue
                add(other.id, label(other), "Memory", "/memories/" + other.id, rel)
                scores.append(dict(id=other.id, cosine=score, relation=rel))
            if relation in ("", "Similar", "Exact duplicate"):
                same = Memory.digest == m.digest
                condition = (
                    same
                    if relation == "Exact duplicate"
                    else (
                        (dist <= 1 - policy(s).similar) & ~same
                        if relation == "Similar"
                        else (dist <= 1 - policy(s).similar) | same
                    )
                )
                for other, score in (
                    candidates.add_columns(1 - dist)
                    .filter(~Memory.id.in_(decided), condition)
                    .order_by(dist, Memory.id)
                    .limit(size)
                ):
                    rel = "Exact duplicate" if other.digest == m.digest else "Similar"
                    add(other.id, label(other), "Memory", "/memories/" + other.id, rel)
                    scores.append(dict(id=other.id, cosine=score, relation=rel))
    return dict(nodes=list(nodes.values()), edges=edges, scores=scores)


@router.post("/memories/{key}/relationships/{other}")
def decide(
    key: ID, other: ID, decision: Literal["Confirmed", "Dismissed"], s: DB, u: Me
):
    if key == other:
        raise HTTPException(422, "Choose two distinct memories.")
    ids = sorted([key, other])
    pair = (
        allowed(s, u)
        .filter(Memory.id.in_(ids))
        .order_by(Memory.id)
        .with_for_update(of=Memory)
        .all()
    )
    if len(pair) != 2 or pair[0].owner != pair[1].owner:
        raise HTTPException(404, "Memory unavailable")
    if any(state(s, m, {}) != "Active" for m in pair):
        raise HTTPException(409, "Both memories must be active.")
    vectors = (
        s.query(Generation)
        .join(Model, Model.id == Generation.model)
        .filter(Generation.memory.in_(ids), Generation.active, Model.revision == REV)
        .order_by(Generation.memory)
        .all()
    )
    if len(vectors) != 2:
        raise HTTPException(409, "Compatible embeddings required.")
    score = (
        s.query(1 - Generation.vector.cosine_distance(vectors[0].vector))
        .filter(Generation.id == vectors[1].id)
        .scalar()
    )
    row = s.query(Relationship).filter_by(first_id=ids[0], second_id=ids[1]).first()
    if not row:
        if score < policy(s).similar and pair[0].digest != pair[1].digest:
            raise HTTPException(409, "This pair is outside the similarity threshold.")
        row = Relationship(first_id=ids[0], second_id=ids[1])
        s.add(row)
    row.actor = u.id
    row.decision = decision
    row.evidence = dict(cosine=score, revision=REV, generations=[v.id for v in vectors])
    for m in pair:
        event(s, s.get(Document, m.document), u.id, decision + " relationship", m)
    s.commit()
    return dict(decision=decision)


@router.post("/memories/{key}/{action}")
def change(
    key: ID,
    action: Literal["activate", "deactivate", "archive", "re-embed"],
    s: DB,
    u: Me,
):
    m = find(s, u, key)
    d = document(s, u, m.document)
    s.refresh(m, with_for_update=True)
    if action == "re-embed":
        j = enqueue(s, u, d.id, True, m.version, m.chunk, m.kind)
        s.commit()
        return job(s, j)
    if m.status in ("Archived", "Superseded"):
        raise HTTPException(409, "Historical memory")
    if action == "activate":
        from .services.firewall import Batch

        if (
            Batch(s, u, [d.id], maintenance=True).evaluate(
                d, s.get(Version, m.version), "EMBEDDING_PUBLISH", m.kind
            )["enforced"]
            != "ALLOW"
        ):
            raise HTTPException(409, "Activation restricted by firewall.")
        if (
            m.status not in ("Inactive", "Blocked")
            or state(s, m, {}) == "Superseded"
            or not eligibility(s, d, s.get(Version, m.version))["eligible"]
            or not s.query(Generation).filter_by(memory=m.id, active=True).first()
        ):
            raise HTTPException(409, "Cannot activate this memory")
        m.activated = now()
    if action == "deactivate" and m.status != "Active":
        raise HTTPException(409, "Memory is not active")
    m.status = {"activate": "Active", "deactivate": "Inactive", "archive": "Archived"}[
        action
    ]
    event(s, d, u.id, m.status, m)
    notify(s, m.owner, "Memory · " + m.status, d.id)
    s.commit()
    return describe(s, m, {})


@router.get("/embedding-jobs")
def jobs(s: DB, u: Me, p: int = Page, status: str = ""):
    rows = own(s.query(Task), Task, u)
    if status:
        rows = rows.filter_by(status=status)
    return page(rows.order_by(Task.created.desc()), p, lambda j: job(s, j))


@router.get("/embedding-jobs/{key}")
def one_job(key: ID, s: DB, u: Me):
    return job(s, get(s, Task, key, u))


@router.post("/embedding-jobs/{key}/{action}")
def control(key: ID, action: Literal["retry", "cancel"], s: DB, u: Me):
    j = get(s, Task, key, u)
    s.refresh(j, with_for_update=True)
    d = document(s, u, s.get(Version, j.version).document)
    if action == "cancel" and j.status in ("Queued", "Processing"):
        j.status = j.stage = "Cancelled"
        j.finished = now()
        event(s, d, u.id, "Cancelled", j=j)
    elif action == "retry" and j.status in ("Failed", "Cancelled"):
        j = enqueue(
            s,
            u,
            d.id,
            j.settings["force"],
            j.version,
            j.settings["chunk"],
            j.settings["kind"],
        )
    else:
        raise HTTPException(409, "Job state changed")
    s.commit()
    return job(s, j)


@router.get("/memory-timeline")
@router.get("/memories/{key}/timeline")
@router.get("/embedding-jobs/{job_id}/events")
def timeline(
    s: DB,
    u: Me,
    p: int = Page,
    key: ID = None,
    job_id: ID = None,
    document_id: ID = None,
    q: str = Query("", max_length=120),
    start: date | None = None,
    end: date | None = None,
    source: ID = None,
    actor: ID = None,
):
    rows = own(s.query(Event), Event, u).filter(
        (Event.memory == None)
        | Event.memory.in_(allowed(s, u).with_entities(Memory.id))
    )
    if actor and u.admin:
        rows = rows.filter(Event.actor == actor)
    if source:
        rows = rows.filter(
            Event.document.in_(s.query(Document.id).filter_by(source=source))
        )
    if q:
        rows = rows.filter(
            Event.action.icontains(q, autoescape=True)
            | Event.document.in_(
                s.query(Document.id).filter(
                    Document.title.icontains(q, autoescape=True)
                )
            )
        )
    rows = dates(rows, Event.created, start, end)
    if key:
        rows = rows.filter_by(memory=find(s, u, key).id)
    if job_id:
        rows = rows.filter_by(job=get(s, Task, job_id, u).id)
    if document_id:
        rows = rows.filter_by(document=document_id)
    return page(
        rows.order_by(Event.created.desc()),
        p,
        lambda e: dict(
            **fields(e), by=name(s, e.actor), title=s.get(Document, e.document).title
        ),
    )


@router.post("/search/{mode}", dependencies=[Depends(limit)])
def search(
    mode: Literal["semantic", "keyword", "hybrid"],
    body: Search,
    s: DB,
    u: Me,
    request: Request,
):
    try:
        return retrieve(s, u, mode, body, request.state.sid)
    except HTTPException as exc:
        if exc.status_code in (422, 503):
            s.rollback()
            log(s, u, "Search failed · " + mode, "Retrieval", outcome="Failure")
            s.commit()
        raise


def dates(rows, column, start, end):
    if start and end and start > end:
        raise HTTPException(422, "End date must follow start date.")
    day = func.date(func.timezone("UTC", column))
    if start:
        rows = rows.filter(day >= start)
    if end:
        rows = rows.filter(day <= end)
    return rows


def requests(
    s: DB,
    u: Me,
    memory: ID = None,
    mode: Literal["semantic", "keyword", "hybrid"] | None = None,
    document_id: ID = None,
    start: date | None = None,
    end: date | None = None,
    actor: ID = None,
    sort: Literal["recent", "slowest", "fastest"] = "recent",
):
    owner = actor if actor and u.admin else u.id
    from .services.firewall import SEARCH

    visible = allowed(
        s, u, SEARCH + (("RETRIEVAL_EXPORT",) if s.info.get("export") else ())
    ).with_entities(Memory.id)
    hidden = (
        s.query(Result.request)
        .join(Generation, Result.generation == Generation.id)
        .filter(~Generation.memory.in_(visible))
    )
    rows = (
        s.query(Retrieval)
        .filter_by(owner=owner, hidden=False)
        .filter(~Retrieval.id.in_(hidden))
    )
    if mode:
        rows = rows.filter_by(mode=mode)
    if memory or document_id:
        hits = (
            s.query(Result.request)
            .join(Generation, Result.generation == Generation.id)
            .join(Memory, Generation.memory == Memory.id)
        )
        if memory:
            hits = hits.filter(Memory.id == find(s, u, memory).id)
        if document_id:
            hits = hits.filter(Memory.document == get(s, Document, document_id, u).id)
        rows = rows.filter(Retrieval.id.in_(hits))
    rows = dates(rows, Retrieval.created, start, end)
    if sort != "recent":
        rows = rows.order_by(
            Retrieval.duration_ms.desc() if sort == "slowest" else Retrieval.duration_ms
        )
    return rows.order_by(Retrieval.created.desc(), Retrieval.id)


LogRows = Depends(requests)


@router.get("/retrieval-logs")
@router.get("/search/history")
def history(s: DB, u: Me, p: int = Page, rows=LogRows):
    return page(
        rows,
        p,
        lambda r: dict(**fields(r), personal=r.owner == u.id, by=name(s, r.owner)),
    )


@router.get("/retrieval-logs/export")
def export(s: DB, u: Me, rows=LogRows):
    import csv
    import io

    from fastapi import Response

    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["request", "created", "mode", "results", "duration_ms"])
    for row in rows.yield_per(200):
        writer.writerow(
            [row.id, row.created.isoformat(), row.mode, row.count, row.duration_ms]
        )
    log(s, u, "Retrieval logs exported", "Retrieval")
    s.commit()
    return Response(
        out.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=retrieval.csv"},
    )


@router.get("/retrieval-logs/{key}/results")
def results(key: ID, s: DB, u: Me):
    if (
        not own(s.query(Retrieval), Retrieval, u)
        .filter_by(id=key, hidden=False)
        .first()
    ):
        raise HTTPException(404, "Request unavailable")
    return [
        dict(**fields(r), memory=g.memory)
        for r, g in s.query(Result, Generation)
        .join(Generation, Generation.id == Result.generation)
        .join(Memory, Memory.id == Generation.memory)
        .filter(
            Result.request == key,
            Memory.id.in_(
                allowed(s, u, ("MEMORY_SEARCH", "MEMORY_RETRIEVE")).with_entities(
                    Memory.id
                )
            ),
        )
        .order_by(Result.rank)
    ]


@router.delete("/search/history/{key}")
def forget(key: ID, s: DB, u: Me):
    row = s.query(Retrieval).filter_by(owner=u.id, id=key).first()
    if not row:
        raise HTTPException(404, "Request unavailable")
    row.hidden = True
    log(s, u, "Search history hidden", "Retrieval", key)
    s.commit()
    return {"hidden": True}


@router.get("/settings/memory")
def settings(s: DB, u: Admin):
    return policy(s)


@router.put("/settings/memory")
def save_settings(body: Policy, s: DB, u: Admin):
    s.add(Settings(author=u.id, data=body.model_dump()))
    log(s, u, "Memory settings updated")
    s.commit()
    return body


@router.get("/health/vector-database")
@router.get("/health/embedding-model")
@router.get("/health/memory-worker")
@router.get("/embeddings/status")
def health(s: DB, u: Me):
    row = s.query(Model).filter_by(revision=REV).first()
    return dict(
        vector=s.scalar(
            text("select extversion from pg_extension where extname='vector'")
        ),
        worker=bool(
            row and row.heartbeat and row.heartbeat > now() - timedelta(seconds=90)
        ),
        status=row.status if row else "Unavailable",
        installed=(CACHE / "model.safetensors").exists(),
        model=MODEL,
        revision=REV,
        defaults=policy(s),
    )


@router.post("/embeddings/models/{key}/validate", dependencies=[Depends(limit)])
def validate_model(key: ID, s: DB, u: Admin):
    from app.services.retrieval import query_vector

    model = get(s, Model, key)
    if model.revision != REV:
        raise HTTPException(409, "Incompatible revision")
    dims = len(query_vector("Public library hours"))
    log(s, u, "Validated embedding model", "Model", key)
    s.commit()
    return dict(dimensions=dims, revision=REV)


@router.get("/embeddings/models")
def models(s: DB, u: Admin):
    rows = []
    for m in s.query(Model):
        q = s.query(Generation).filter_by(model=m.id)
        rows.append(
            dict(
                **fields(m),
                current_vectors=q.filter_by(active=True).count(),
                historical_vectors=q.filter_by(active=False).count(),
                last_generation=q.with_entities(func.max(Generation.created)).scalar(),
                vector_bytes=q.with_entities(
                    func.sum(func.pg_column_size(Generation.vector))
                ).scalar()
                or 0,
            )
        )
    return rows


@router.get("/dashboard/memory-trends")
def trends(s: DB, u: Me, days: int = Query(30, ge=1, le=365)):
    today = now().date()
    series = {
        today - timedelta(days=i): dict(
            day=str(today - timedelta(days=i)), memories=0, embeddings=0, searches=0
        )
        for i in reversed(range(days))
    }
    rows = allowed(s, u)
    for label, q, col in [
        ("memories", rows, Memory.created),
        (
            "embeddings",
            rows.join(Generation, Generation.memory == Memory.id),
            Generation.created,
        ),
        ("searches", s.query(Retrieval).filter_by(owner=u.id), Retrieval.created),
    ]:
        day = func.date(func.timezone("UTC", col))
        for bucket, count in (
            q.with_entities(day, func.count()).filter(day >= min(series)).group_by(day)
        ):
            if bucket in series:
                series[bucket][label] = count
    return list(series.values())


@router.get("/dashboard/memory")
def stats(s: DB, u: Me):
    from collections import Counter

    cache = {}
    rows = allowed(s, u)
    states = Counter()
    categories = Counter()
    sources = Counter()
    for m in rows:
        sources[m.provenance["source_name"] or "Unlinked"] += 1
        states[state(s, m, cache)] += 1
        categories[m.provenance["category"]] += 1
    jobs = own(s.query(Task), Task, u)
    logs = s.query(Retrieval).filter_by(owner=u.id)
    return dict(
        total=sum(states.values()),
        states=states,
        categories=categories,
        sources=sources,
        embeddings=rows.join(Generation, Generation.memory == Memory.id).count(),
        jobs=dict(
            jobs.with_entities(Task.status, func.count()).group_by(Task.status).all()
        ),
        requests=logs.count(),
        average_ms=logs.with_entities(func.avg(Retrieval.duration_ms)).scalar(),
        modes=dict(
            logs.with_entities(Retrieval.mode, func.count())
            .group_by(Retrieval.mode)
            .all()
        ),
    )
