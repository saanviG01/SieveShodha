"""Frontier joins return narrow references. Project metadata only after authorization."""

from sqlalchemy import String, or_, select
from sqlalchemy.orm import aliased

from app.chat_db import Chat, Evidence, Response
from app.db import Chunk, Content, Version, now
from app.memory_db import Generation, Memory, Relationship, Result, Retrieval
from app.scanner_db import Finding
from app.scanner_db import Result as Assessment
from app.services.memory import policy

from .permissions import TABLE
from .types import Edge

DIRECT = [
    ("document", "version", "document", "HAS_VERSION"),
    ("version", "content", "version", "EXTRACTED_AS"),
    ("content", "chunk", "content", "CONTAINS_CHUNK"),
    ("chunk", "memory", "chunk", "GENERATED_MEMORY"),
    ("memory", "generation", "memory", "EMBEDDED_AS"),
    ("embedding_job", "generation", "job", "PRODUCED_GENERATION"),
    ("model", "generation", "model", "MODEL_FOR"),
    ("retrieval", "response", "retrieval", "REQUEST_FOR"),
    ("source", "document", "source", "SOURCE_OF"),
    ("version", "processing", "version", "PROCESSED_BY"),
    ("processing", "content", "job", "PUBLISHED"),
    ("content", "section", "content", "CONTAINS_SECTION"),
    ("version", "version", "restored", "RESTORED_FROM"),
    ("version", "scan", "version", "SCANNED_BY"),
    ("memory", "scan", "memory", "SCANNED_BY"),
    ("finding", "review", "finding", "REVIEWED"),
    ("version", "decision", "version", "EVALUATED_BY"),
]
STATES = [
    "RETRIEVED_FOR_RESPONSE",
    "SELECTED_FOR_CONTEXT",
    "CONTEXT_REFERENCE",
    "PROVIDED_TO_MODEL",
    "CITED_BY",
]
RELATIONS = sorted(
    {r for *_, r in DIRECT}
    | set(STATES)
    | {
        "SNAPSHOT_SOURCE",
        "VERSION_SUCCESSOR",
        "HAS_FINDING",
        "LOCATION_OVERLAP",
        "RETURNED_IN",
        "CONFIRMED",
        "DISMISSED",
        "POTENTIAL_CONFLICT",
        "DUPLICATE_CANDIDATE",
        "EXACT_MATCH",
        "SIMILAR",
        "SHARED_CONTENT",
    }
)


def frontier(access, groups, q, limits):
    s = access.s
    cap = max(q.nodes * 2, 50)

    def fetch(stmt):
        rows = s.execute(stmt.limit(cap + 1)).all()
        if len(rows) > cap:
            limits.add("candidate budget")
        return rows[:cap]

    def wanted(r):
        return not q.relations or r in q.relations

    def directions(a, b):
        if q.kinds and (
            a not in q.kinds
            and a != q.root.type
            or b not in q.kinds
            and b != q.root.type
        ):
            return
        if groups.get(a) and q.direction != "reverse":
            yield True, groups[a]
        if groups.get(b) and q.direction != "forward":
            yield False, groups[b]

    def edge(
        a,
        i,
        b,
        j,
        r,
        table,
        key,
        created,
        evidence="Database reference",
        directed=True,
        **metadata,
    ):
        src, dst = a + ":" + i, b + ":" + j
        return Edge(
            id=f"{r}:{key}:{i}:{j}",
            source=src,
            target=dst,
            relation=r,
            evidence=evidence,
            reference=table + ":" + key,
            created=created,
            directed=directed,
            metadata=metadata,
        )

    def private(stmt):
        return stmt.join(Chat, Chat.id == Response.chat).where(
            Chat.owner == access.u.id, Chat.expires > now()
        )

    for forward, ids in directions("generation", "response"):
        if not any(wanted(r) for r in STATES):
            continue
        col = Evidence.manifest["generation"].astext if forward else Evidence.response
        stmt = (
            private(select(Evidence).join(Response, Response.id == Evidence.response))
            .where(col.in_(ids))
            .order_by(Evidence.id)
        )
        for (link,) in fetch(stmt):
            x = link.manifest
            if not access.node("response", link.response):
                continue
            r = access.get(Response, link.response)
            ref = x.get("ref")
            cited = bool(
                r.answer
                and ref
                and x.get("cited")
                and any(y["ref"] == ref for y in r.validation.get("markers", []))
            )
            for rel, ok in zip(
                STATES, [True, x.get("selected"), ref, x.get("provided"), cited]
            ):
                if ok and wanted(rel):
                    yield edge(
                        "generation",
                        x["generation"],
                        "response",
                        r.id,
                        rel,
                        Evidence.__tablename__,
                        link.id,
                        link.created,
                        {
                            "CITED_BY": "Validated citation",
                            "PROVIDED_TO_MODEL": "Confirmed context delivery",
                        }.get(rel, "Historical manifest"),
                        rank=link.rank,
                        context=ref,
                        excluded=x.get("excluded"),
                        delivery="Confirmed"
                        if x.get("provided")
                        else "Unknown"
                        if ref
                        else "Excluded",
                    )
    if wanted("RETURNED_IN"):
        for f, ids in directions("generation", "retrieval"):
            stmt = (
                select(Result)
                .join(Retrieval, Retrieval.id == Result.request)
                .where(
                    Retrieval.owner == access.u.id,
                    ~Retrieval.hidden,
                    (Result.generation if f else Result.request).in_(ids),
                )
                .order_by(Result.id)
            )
            for (x,) in fetch(stmt):
                if access.usage(x.generation):
                    yield edge(
                        "generation",
                        x.generation,
                        "retrieval",
                        x.request,
                        "RETURNED_IN",
                        Result.__tablename__,
                        x.id,
                        x.created,
                        rank=x.rank,
                    )
    if wanted("HAS_FINDING"):
        for f, ids in directions("scan", "finding"):
            stmt = (
                select(Assessment.job, Finding.id, Finding.created)
                .join_from(Assessment, Finding, Finding.result == Assessment.id)
                .where((Assessment.job if f else Finding.id).in_(ids))
                .order_by(Finding.id)
            )
            for i, j, t in fetch(stmt):
                yield edge(
                    "scan", i, "finding", j, "HAS_FINDING", Finding.__tablename__, j, t
                )
    # A document scan uses extraction-relative offsets. Direct memory scans use
    # segment-relative offsets and are already linked through the scan target.
    if wanted("LOCATION_OVERLAP") and q.related:
        from app.scanner_db import Scan

        for f, ids in directions("chunk", "finding"):
            stmt = (
                select(Chunk.id, Finding.id, Finding.created)
                .join_from(Chunk, Content, Chunk.content == Content.id)
                .join(
                    Assessment,
                    Assessment.snapshot["extraction"].astext == Content.id.cast(String),
                )
                .join(Scan, Scan.id == Assessment.job)
                .join(Finding, Finding.result == Assessment.id)
                .where(
                    (Chunk.id if f else Finding.id).in_(ids),
                    Scan.memory.is_(None),
                    Scan.version == Content.version,
                    Finding.location["start"].as_integer() < Chunk.end,
                    Finding.location["end"].as_integer() > Chunk.start,
                )
                .order_by(Finding.id, Chunk.id)
            )
            for i, j, t in fetch(stmt):
                yield edge(
                    "chunk",
                    i,
                    "finding",
                    j,
                    "LOCATION_OVERLAP",
                    Finding.__tablename__,
                    j,
                    t,
                    "Scanner offset overlap",
                    False,
                )
    if wanted("SNAPSHOT_SOURCE"):
        for f, ids in directions("source", "version"):
            col = Version.provenance["source"]["id"].astext
            for i, j, t in fetch(
                select(col, Version.id, Version.created)
                .where((col if f else Version.id).in_(ids), col.isnot(None))
                .order_by(Version.id)
            ):
                from uuid import UUID

                try:
                    i = str(UUID(i))
                except ValueError:
                    continue
                yield edge(
                    "source",
                    i,
                    "version",
                    j,
                    "SNAPSHOT_SOURCE",
                    Version.__tablename__,
                    j,
                    t,
                    "Recorded provenance",
                )
    for a, b, field, rel in DIRECT:
        if (
            rel == "EVALUATED_BY"
            and rel not in q.relations
            and q.root.type != "decision"
        ):
            continue
        if not wanted(rel):
            continue
        for f, ids in directions(a, b):
            cls = TABLE[b]
            col = getattr(cls, field)
            stmt = select(col, cls.id, cls.created).where(
                (col if f else cls.id).in_(ids), col.isnot(None)
            )
            if b == "response":
                stmt = private(stmt)
            if b == "decision":
                stmt = stmt.where(
                    cls.subject == access.u.id, cls.created < access.started
                )
            rows = fetch(stmt.order_by(cls.id))
            target = TABLE[b if f else a]
            if target.__tablename__ in (
                "memory_entries",
                "memory_versions",
                "document_chunks",
                "document_sections",
                "extracted_contents",
            ):
                access.load(target, [j if f else i for i, j, _ in rows])
            for i, j, t in rows:
                yield edge(a, i, b, j, rel, cls.__tablename__, j, t)
    if wanted("VERSION_SUCCESSOR"):
        for f, ids in directions("version", "version"):
            v = aliased(Version)
            stmt = (
                select(Version.id, v.id, v.created)
                .join_from(
                    Version,
                    v,
                    (v.document == Version.document) & (v.number == Version.number + 1),
                )
                .where((Version.id if f else v.id).in_(ids))
            )
            for i, j, t in fetch(stmt):
                yield edge(
                    "version",
                    i,
                    "version",
                    j,
                    "VERSION_SUCCESSOR",
                    Version.__tablename__,
                    j,
                    t,
                    "Consecutive version numbers",
                )
    if q.related and (groups.get("finding") or groups.get("version")):
        from app.scanner import show

        stmt = (
            select(Finding)
            .where(
                Finding.related.isnot(None),
                Finding.code.in_(["duplicates", "conflict"]),
                or_(
                    Finding.id.in_(groups.get("finding", [])),
                    Finding.related.in_(groups.get("version", [])),
                ),
            )
            .order_by(Finding.id)
        )
        for (finding,) in fetch(stmt):
            rel = (
                "POTENTIAL_CONFLICT"
                if finding.code == "conflict"
                else "DUPLICATE_CANDIDATE"
            )
            if (
                wanted(rel)
                and access.node("finding", finding.id)
                and access.node("version", finding.related)
                and show(s, finding)["related"]
            ):
                yield edge(
                    "finding",
                    finding.id,
                    "version",
                    finding.related,
                    rel,
                    Finding.__tablename__,
                    finding.id,
                    finding.created,
                    "Scanner candidate",
                    False,
                    review=finding.status,
                )
    if q.related and groups.get("memory"):
        ids = groups["memory"]
        R = Relationship
        stmt = (
            select(R)
            .where(or_(R.first_id.in_(ids), R.second_id.in_(ids)))
            .order_by(R.id)
        )
        for (r,) in fetch(stmt):
            if r.decision == "Dismissed" and not (
                q.dismissed and (access.u.admin or r.actor == access.u.id)
            ):
                continue
            if wanted(r.decision.upper()):
                yield edge(
                    "memory",
                    r.first_id,
                    "memory",
                    r.second_id,
                    r.decision.upper(),
                    R.__tablename__,
                    r.id,
                    r.updated,
                    "Human review",
                    False,
                    cosine=r.evidence.get("cosine"),
                )
        if len(ids) > 6:
            limits.add("similarity roots")
        for mid in sorted(ids)[:6]:
            m = access.get(Memory, mid)
            g = s.query(Generation).filter_by(memory=mid, active=True).first()
            if not g or m.status != "Active":
                continue
            if not access.usage(g.id):
                continue
            distance = Generation.vector.cosine_distance(g.vector)
            pool = (
                s.query(Memory.id, Generation.id)
                .join(Generation, Generation.memory == Memory.id)
                .filter(
                    Memory.owner == m.owner,
                    Memory.status == "Active",
                    Generation.active,
                    Generation.model == g.model,
                    Memory.id != mid,
                )
                .order_by(Memory.created.desc(), Memory.id)
                .limit(101)
                .all()
            )
            access.load(Generation, [k for _, k in pool])
            access.load(Memory, [i for i, _ in pool])
            permitted = [i for i, k in pool[:100] if access.usage(k)]
            if len(pool) > 100:
                limits.add("similarity window")
            reviewed = (
                select(R.id)
                .where(
                    or_(
                        (R.first_id == mid) & (R.second_id == Memory.id),
                        (R.second_id == mid) & (R.first_id == Memory.id),
                    )
                )
                .exists()
            )
            stmt = (
                select(
                    Memory.id,
                    Memory.digest,
                    Memory.content,
                    Generation.id,
                    Generation.created,
                    1 - distance,
                )
                .join(Generation, Generation.memory == Memory.id)
                .where(
                    Memory.id != mid,
                    Memory.owner == m.owner,
                    Memory.status == "Active",
                    Generation.active,
                    Generation.model == g.model,
                    ~reviewed,
                    Memory.id.in_(permitted),
                    or_(
                        Memory.digest == m.digest,
                        Memory.content == m.content,
                        distance <= 1 - policy(s).similar,
                    ),
                )
                .order_by(distance, Memory.id)
                .limit(11)
            )
            rows = s.execute(stmt).all()
            if len(rows) > 10:
                limits.add("similarity candidates")
            for other, digest, content, gid, t, score in rows[:10]:
                i, j = sorted([mid, other])
                rel = (
                    "EXACT_MATCH"
                    if digest == m.digest
                    else "SHARED_CONTENT"
                    if content == m.content
                    else "SIMILAR"
                )
                if wanted(rel):
                    yield edge(
                        "memory",
                        i,
                        "memory",
                        j,
                        rel,
                        "memory_versions",
                        max(g.id, gid),
                        max(t, g.created),
                        {
                            "SIMILAR": "Estimated cosine similarity",
                            "EXACT_MATCH": "Matching segment digest",
                            "SHARED_CONTENT": "Shared extraction",
                        }[rel],
                        False,
                        cosine=score,
                        generations=sorted([g.id, gid]),
                    )
