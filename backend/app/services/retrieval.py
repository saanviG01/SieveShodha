from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from datetime import date, timedelta
from threading import BoundedSemaphore
from time import perf_counter
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, literal_column

from app.common import ID, fields
from app.db import Document, Login, User, Version, log, now
from app.memory_db import Generation, Memory, Model, Result, Retrieval

from .embeddings import CACHE, REV
from .memory import owned_memories, policy, state
from .firewall import SEARCH, restrict, effective, labels


class Filters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_ids: list[ID] = Field(default_factory=list, max_length=50)
    source_ids: list[ID] = Field(default_factory=list, max_length=50)
    categories: list[str] = Field(default_factory=list, max_length=20)
    memory_types: list[str] = Field(default_factory=list, max_length=3)
    date_from: date | None = None
    date_to: date | None = None
    tag: str = Field("", max_length=80)
    file_type: Literal["", "txt", "pdf", "docx"] = ""


class Search(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    query: str = Field(min_length=1, max_length=1200)
    top_k: int | None = Field(None, ge=1, le=50)
    minimum: float | None = Field(None, ge=-1, le=1)
    filters: Filters = Field(default_factory=Filters)
    sort: Literal["relevance", "date"] = "relevance"


net = None
pool = ProcessPoolExecutor(max_workers=1)
slots = BoundedSemaphore(4)


def encode(query):
    global net
    if net is None:
        from .embeddings import MiniLM

        net = MiniLM()
    try:
        return net.query(query)
    except ValueError:
        return None


def query_vector(query):
    global pool
    if not (CACHE / "model.safetensors").exists() or not slots.acquire(False):
        raise HTTPException(503, "Embedding model unavailable or busy.")
    try:
        vec = pool.submit(encode, query).result(timeout=90)
    except Exception as exc:
        if isinstance(exc, BrokenProcessPool):
            pool = ProcessPoolExecutor(max_workers=1)
        raise HTTPException(503, "Query model unavailable.") from None
    finally:
        slots.release()
    if vec is None:
        raise HTTPException(422, "Shorten the query to fit the model token limit.")
    return vec


def describe(s, m, cache, full=False):
    row = fields(m)
    display = s.info.get("firewall_display", {}).get((m.version, m.kind))
    row["classification"] = (
        display["classification"]
        if display
        else effective(labels(s, [m.document]), s.get(Version, m.version))
    )
    if full:
        row["firewall"] = display
    if not full:
        row["body"] = m.body[:420]
    v = s.get(Version, m.version)
    g = s.query(Generation).filter_by(memory=m.id, active=True).first()
    return dict(
        **row,
        effective=state(s, m, cache),
        review=v.review,
        scan=v.scan,
        integrity=v.integrity,
        embedding="Ready" if g else "Missing",
        generation=g.id if g else None,
        number=g.number if g else None,
    )


def filtered(s, u, f, ids=None):
    q = (
        owned_memories(s, u)
        .filter(Memory.status == "Active")
        .join(Generation, Generation.memory == Memory.id)
        .join(Model, Model.id == Generation.model)
        .filter(Generation.active, Model.revision == REV)
    )
    for column, values in [
        (Memory.document, f.document_ids),
        (Document.source, f.source_ids),
        (Document.category, f.categories),
        (Memory.kind, f.memory_types),
    ]:
        if values:
            q = q.filter(column.in_(values))
    if f.date_from:
        q = q.filter(Memory.created >= f.date_from)
    if f.date_to and f.date_to != date.max:
        q = q.filter(Memory.created < f.date_to + timedelta(days=1))
    if f.tag:
        q = q.filter(Document.tags.icontains(f.tag, autoescape=True))
    if f.file_type:
        q = q.filter(Document.kind == f.file_type)
    if ids is not None:
        q = q.filter(Memory.id.in_(ids))
    ops = (
        SEARCH
        + s.info.get("ops", ())
        + (("MEMORY_VIEW", "MEMORY_GRAPH_VIEW") if s.info.get("graph") else ())
    )
    return restrict(s, u, q, ops, active_only=True)


def retrieve(s, u, mode, body, sid=None):
    started = perf_counter()
    opts = policy(s)
    k = body.top_k or opts.top_k
    minimum = body.minimum if body.minimum is not None else opts.minimum
    vector = None
    uid = u.id
    if mode != "keyword":
        s.commit()
        vector = query_vector(body.query)
        s.expire_all()
        if not s.get(User, uid).active:
            raise HTTPException(403, "Account disabled")
    if (
        sid
        and not s.query(Login)
        .filter(Login.id == sid, Login.owner == uid, Login.expires > now())
        .first()
    ):
        raise HTTPException(401, "Sign in to continue.")
    q = filtered(s, u, body.filters)
    scores = {}
    generations = {}

    def collect(rows, label):
        for rank, (key, gid, value) in enumerate(rows, 1):
            generations[key] = gid
            record = scores.setdefault(key, {})
            record[label] = float(value)
            if mode == "hybrid":
                record["rrf"] = record.get("rrf", 0) + 1 / (60 + rank)

    limit = k * 4 if mode == "hybrid" else k
    if vector is not None:
        distance = Generation.vector.cosine_distance(vector)
        collect(
            q.filter(distance <= 1 - minimum)
            .with_entities(Memory.id, Generation.id, 1 - distance)
            .order_by(distance, Memory.id)
            .limit(limit),
            "cosine",
        )
    if mode != "semantic":
        simple = literal_column("'simple'")
        words = func.to_tsvector(simple, Memory.body)
        query = func.websearch_to_tsquery(simple, body.query)
        rank = func.ts_rank_cd(words, query)
        collect(
            q.filter(words.op("@@")(query))
            .with_entities(Memory.id, Generation.id, rank)
            .order_by(rank.desc(), Memory.id)
            .limit(limit),
            "keyword",
        )
    order = sorted(scores, key=lambda x: -scores[x].get("rrf", 0))[:k]
    s.expire_all()
    cache = {}
    items = []
    # Lock in stable order, then use the original relevance order for display.
    locked = {
        m.id: m
        for m in filtered(s, u, body.filters, order)
        .filter(
            Memory.id.in_(order),
            Memory.status == "Active",
            Generation.active,
            Generation.id.in_(generations.values()),
        )
        .order_by(Memory.id)
        .with_for_update(of=Memory)
    }
    for key in order:
        m = locked.get(key)
        if not m or state(s, m, cache) != "Active":
            continue
        m.hits = Memory.hits + 1
        m.retrieved = now()
        s.flush()
        items.append(dict(**describe(s, m, cache, True), scores=scores[key]))
    if body.sort == "date":
        items.sort(key=lambda r: r["created"], reverse=True)
    ms = round((perf_counter() - started) * 1000)
    entry = Retrieval(
        owner=uid,
        mode=mode,
        params=dict(
            top_k=k,
            minimum=minimum,
            revision=REV if vector is not None else None,
            rrf=60 if mode == "hybrid" else None,
            filters=[key for key, value in body.filters.model_dump().items() if value],
        ),
        count=len(items),
        duration_ms=ms,
    )
    s.add(entry)
    s.flush()
    for i, row in enumerate(items, 1):
        s.add(
            Result(
                request=entry.id,
                generation=row["generation"],
                rank=i,
                scores=row["scores"],
            )
        )
    log(s, u, "Search · " + mode, "Retrieval", entry.id)
    s.commit()
    return dict(items=items, total=len(items), duration_ms=ms, id=entry.id)
