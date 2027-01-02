import os
from collections import Counter, defaultdict, deque
from time import monotonic

from fastapi import HTTPException
from sqlalchemy import text

from app.chat_db import Response
from app.db import Chunk, Content, Document, Version, now
from app.firewall_db import Label, Revision
from app.memory_db import Event, Generation, Memory, Model
from app.services import firewall as fw
from app.services.embeddings import REV

from .edges import RELATIONS, frontier
from .permissions import Access
from .types import Graph, Issue, Path, Simulation


def split(key):
    return key.split(":", 1)


def paths(q, edges, limits):
    if not q.destination:
        return []
    adj = defaultdict(list)
    for e in edges:
        if not e.directed or q.direction != "reverse":
            adj[e.source].append((e.target, e))
        if not e.directed or q.direction != "forward":
            adj[e.target].append((e.source, e))
    queue = deque([([q.root.key], [], False)])
    out = []
    budget = 3000
    while queue:
        nodes, links, assoc = queue.popleft()
        if nodes[-1] == q.destination.key:
            out.append(Path(nodes=nodes, edges=links, association=assoc))
            if len(out) >= q.paths:
                if queue:
                    limits.add("path count")
                break
        elif len(links) < q.depth:
            for k, e in adj[nodes[-1]]:
                if k in nodes:
                    continue
                budget -= 1
                if budget < 0:
                    limits.add("path search")
                    return out
                queue.append((nodes + [k], links + [e.id], assoc or not e.directed))
    return out


def inspect(access, nodes, edges, limits):
    issues = []
    timeline = []

    def issue(k, msg):
        issues.append(Issue(key=k, reason=msg, detected=now()))

    ids = defaultdict(set)
    for n in nodes.values():
        t, i = split(n.key)
        ids[t].add(i)
        timeline.append({"key": n.key, "at": n.created, "event": t + " created"})
        if n.metadata.get("finished"):
            timeline.append(
                {"key": n.key, "at": n.metadata["finished"], "event": t + " finished"}
            )
    memories = [access.get(Memory, i) for i in ids["memory"]]
    access.load(Chunk, [m.chunk for m in memories])
    access.load(Content, [m.content for m in memories])
    present = (
        {
            i
            for (i,) in access.s.query(Generation.memory).filter(
                Generation.memory.in_(ids["memory"])
            )
        }
        if memories
        else set()
    )
    for m in memories:
        k = "memory:" + m.id
        c = access.get(Chunk, m.chunk)
        a = access.get(Content, m.content)
        if (
            not c
            or not a
            or c.content != m.content
            or a.version != m.version
            or m.position != c.position
        ):
            issue(k, "Inconsistent chunk or extraction reference")
        if not m.provenance:
            issue(k, "Missing memory provenance")
        if m.id not in present:
            issue(k, "No recorded generation")
    for i in ids["version"]:
        v = access.get(Version, i)
        if not v.provenance:
            issue("version:" + i, "No recorded snapshot")
    for cls, field, kind in [
        (Event, Event.memory, "memory"),
        (Label, Label.version, "version"),
    ]:
        if not ids[kind]:
            continue
        events = (
            access.s.query(cls)
            .filter(field.in_(ids[kind]))
            .order_by(cls.created.desc())
            .limit(201)
            .all()
        )
        if len(events) > 200:
            limits.add("event window")
        for x in events[:200]:
            timeline.append(
                {
                    "key": kind + ":" + getattr(x, field.key),
                    "at": x.created,
                    "event": x.action if cls == Event else "Classification recorded",
                }
            )
    for key in ids["response"]:
        row = access.get(Response, key)
        if (
            row.answer
            and row.events
            and any(
                e.relation == "CITED_BY" and e.target == "response:" + key
                for e in edges
            )
        ):
            from datetime import datetime

            timeline.append(
                {
                    "key": "response:" + key,
                    "event": "Validated citation published",
                    "at": datetime.fromisoformat(row.events[-1]["time"]),
                }
            )
    # Kahn's algorithm over directed lineage only.
    incoming = Counter()
    adj = defaultdict(list)
    for e in edges:
        if e.directed:
            adj[e.source].append(e.target)
            incoming[e.target] += 1
    pending = deque(k for k in nodes if not incoming[k])
    while pending:
        for k in adj[pending.popleft()]:
            incoming[k] -= 1
            if not incoming[k]:
                pending.append(k)
    if any(incoming.values()):
        issue(
            next(k for k in incoming if incoming[k]),
            "Directed cycle in this neighborhood",
        )
    return issues, sorted(timeline, key=lambda x: x["at"], reverse=True)


def impact(a, q, nodes, edges):
    # Count records reachable without ever crossing an association or revision transition.
    adj = defaultdict(set)
    for e in edges:
        if not e.directed or e.relation in ("RESTORED_FROM", "VERSION_SUCCESSOR"):
            continue
        if e.relation == "SOURCE_OF" and q.root.type == "source":
            continue
        if q.direction != "reverse":
            adj[e.source].add(e.target)
        if q.direction != "forward":
            adj[e.target].add(e.source)
    seen = {q.root.key}
    queue = deque(seen)
    while queue:
        for k in adj[queue.popleft()] - seen:
            seen.add(k)
            queue.append(k)
    usage = defaultdict(set)
    for e in edges:
        if e.source in seen and e.target in seen and e.target.startswith("response:"):
            usage[e.relation].add(e.target)
    usage["retrieval_only"] = (
        usage["RETRIEVED_FOR_RESPONSE"] - usage["PROVIDED_TO_MODEL"] - usage["CITED_BY"]
    )
    # Deduplicate requests and published responses per exact segment and document.
    ranks = defaultdict(lambda: defaultdict(set))
    for e in edges:
        if (
            e.source not in seen
            or e.target not in seen
            or e.relation not in ("RETURNED_IN", "CITED_BY")
        ):
            continue
        gen = a.get(Generation, split(e.source)[1])
        mem = a.get(Memory, gen.memory)
        for k in ("memory:" + mem.id, "document:" + mem.document):
            if k in seen:
                ranks[k][e.relation].add(e.target)
    sim = None
    if q.scenario:
        proposal = None
        if q.scenario == "policy" and (
            not a.u.admin
            or not q.proposal
            or not (proposal := a.s.get(Revision, q.proposal))
        ):
            raise HTTPException(404, "Unavailable")
        eligible = projected = unknown = 0
        batches = {}
        mids = [split(k)[1] for k in seen if k.startswith("memory:")]
        active = {
            i
            for (i,) in a.s.query(Generation.memory)
            .join(Model, Model.id == Generation.model)
            .filter(
                Model.revision == REV, Generation.memory.in_(mids), Generation.active
            )
        }
        for i in mids:
            m = a.get(Memory, i)
            v = a.get(Version, m.version)
            d = a.get(Document, m.document)
            if (
                m.status != "Active"
                or i not in active
                or not a.permit(v, m.kind, fw.SEARCH)
                or a.batches[d.id].cache[v.id][0]["content"] != m.content
            ):
                continue
            eligible += 1
            if q.scenario in ("classification", "policy"):
                if d.id not in batches:
                    batches[d.id] = fw.Batch(a.s, a.u, [d.id], proposal=proposal)
                outcomes = [
                    batches[d.id].evaluate(
                        d,
                        v,
                        op,
                        m.kind,
                        False,
                        level="Restricted" if not proposal else None,
                    )["evaluated"]
                    for op in fw.SEARCH
                ]
                projected += all(o == "ALLOW" for o in outcomes)
                unknown += "INDETERMINATE" in outcomes
        sim = Simulation(
            scenario=q.scenario,
            eligible=eligible,
            projected=projected,
            unknown=unknown,
            historical_answers=len(usage["CITED_BY"]),
        )
    direct = len(adj[q.root.key])
    return {
        "direct": direct,
        "indirect": len(seen) - 1 - direct,
        "counts": Counter(nodes[k].type for k in seen),
        "usage": {k: len(v) for k, v in usage.items()},
        "rankings": [
            {
                "key": k,
                "retrievals": len(values["RETURNED_IN"]),
                "citations": len(values["CITED_BY"]),
            }
            for k, values in sorted(ranks.items())
        ],
        "associations": sum(not e.directed for e in edges),
        "simulation": sim,
    }


def analyze(s, u, q, pulse=None):
    start = monotonic()
    deadline = start + min(30, max(1, int(os.getenv("DEPENDENCY_SECONDS", "8"))))
    s.execute(text("SET LOCAL statement_timeout='5s'"))
    if set(q.relations) - set(RELATIONS):
        raise HTTPException(422, "Unknown relationship")
    a = Access(s, u)
    root = a.node(q.root.type, q.root.id)
    if not root or q.current and root.historical:
        raise HTTPException(404, "Record unavailable")
    nodes = {root.key: root}
    links = {}
    limits = set()
    pending = [root.key]
    for depth in range(1, q.depth + 1):
        if not pending:
            break
        if pulse:
            pulse()
        groups = defaultdict(set)
        for key in pending:
            t, k = split(key)
            groups[t].add(k)
        pending = []
        for edge in frontier(a, groups, q, limits):
            if monotonic() > deadline:
                limits.add("time")
                break
            if edge.id in links:
                continue
            if (
                edge.relation == "EVALUATED_BY"
                and "EVALUATED_BY" not in q.relations
                and root.type != "decision"
            ):
                continue
            if (
                edge.relation in ("VERSION_SUCCESSOR", "RESTORED_FROM", "SOURCE_OF")
                and q.scenario
            ):
                continue
            other = edge.target if edge.source in nodes else edge.source
            if other not in nodes:
                t, k = split(other)
                if q.kinds and t not in q.kinds:
                    continue
                n = a.node(t, k)
                if not n or q.current and n.historical:
                    continue
                if t in ("response", "retrieval", "finding", "decision", "scan") and (
                    q.start
                    and n.created.date() < q.start
                    or q.end
                    and n.created.date() > q.end
                ):
                    continue
                if len(nodes) >= q.nodes:
                    limits.add("nodes")
                    break
                n.depth = depth
                nodes[other] = n
                pending.append(other)
            edge.historical = (
                nodes[edge.source].historical or nodes[edge.target].historical
            )
            links[edge.id] = edge
            if len(links) >= q.edges:
                limits.add("edges")
                break
        if limits.intersection({"time", "nodes", "edges"}):
            break
    if pending and not limits.intersection({"nodes", "edges", "time"}):
        limits.add("depth boundary")
    edges = list(links.values())
    routes = paths(q, edges, limits)
    issues, timeline = inspect(a, nodes, edges, limits)
    summary = impact(a, q, nodes, edges)
    if monotonic() > deadline:
        limits.add("time")
    if any(t <= now() for t in a.deadlines):
        raise HTTPException(403, "Access changed")
    for batch in a.batches.values():
        if (
            batch.deadline
            and batch.deadline <= now()
            or any(batch.t < t <= now() for t in batch.grants.values())
        ):
            raise HTTPException(403, "Access changed")
    return Graph(
        nodes=list(nodes.values()),
        edges=edges,
        paths=routes,
        impact=summary,
        issues=issues,
        timeline=timeline,
        coverage={
            "truncated": bool(limits),
            "limits": sorted(limits),
            "depth": max(n.depth for n in nodes.values()),
            "elapsed_ms": int((monotonic() - start) * 1000),
        },
    )
