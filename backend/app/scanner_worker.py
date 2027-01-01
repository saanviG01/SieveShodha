"""Durable queue. A supervisor owns leases and limits each child process."""

import signal
import time
from datetime import timedelta
from multiprocessing import Process
from uuid import uuid4

from sqlalchemy import func, text
from sqlalchemy.orm import aliased

from app.common import notify
from app.db import (
    Check,
    Chunk,
    Content,
    Document,
    Section,
    Session,
    Version,
    log,
    now,
)
from app.memory_db import Generation, Memory
from app.scanner_db import Finding, Result, Run, Scan, Worker
from app.services.fingerprint import fingerprint, sha
from app.services.security.eligibility import candidates, decision, enqueue, inputs
from app.services.security.orchestrator import inspect
from app.services.security.registry import digest, revision, rules, settings
from app.services.versions import current
from app.storage import storage


def finish(s, j, status):
    j.status = j.stage = status
    j.finished = now()
    j.lease = None
    log(s, None, "Scan " + status, "Scanner", j.id)
    if settings(s)["notifications"] and status in (
        "Failed",
        "Partial",
        "Completed",
        "Superseded",
    ):
        notify(
            s,
            s.get(Document, j.document).owner,
            "Security scan · " + status,
            j.document,
        )


def retry(s, j):
    j.error = "Inspection interrupted or timed out."
    if j.attempts > j.config["settings"]["retries"]:
        finish(s, j, "Failed")
    else:
        j.status = "Queued"
        j.stage = "Retry pending"
        j.progress = 0
        j.lease = None


def claim(worker=None, key=None):
    with Session.begin() as s:
        s.execute(text("SELECT pg_advisory_xact_lock(541029)"))
        q = s.query(Scan)
        for j in (
            q.filter(Scan.status == "Running", Scan.expires <= now())
            .with_for_update(skip_locked=True)
            .limit(20)
        ):
            retry(s, j)
        if q.filter_by(status="Running").count() >= settings(s)["concurrency"]:
            return
        if key:
            q = q.filter_by(id=key)
        j = (
            q.filter_by(status="Queued")
            .order_by(Scan.created)
            .with_for_update(skip_locked=True)
            .first()
        )
        if not j:
            return
        j.worker = worker
        j.lease = str(uuid4())
        j.attempts += 1
        j.status = "Running"
        j.stage = "Loading version"
        j.error = ""
        j.heartbeat = j.started = now()
        j.expires = now() + timedelta(seconds=40)
        log(s, None, "Scan started", "Scanner", j.id)
        return j.id, j.lease, j.config["settings"]["timeout"]


def locked(s, key, lease):
    return (
        s.query(Scan)
        .filter(
            Scan.id == key,
            Scan.status == "Running",
            Scan.lease == lease,
            Scan.expires > now(),
        )
        .with_for_update()
        .first()
    )


def vectors(s, v, m, ids, owner):
    if not ids:
        return []
    a, b = aliased(Memory), aliased(Memory)
    x, y = aliased(Generation), aliased(Generation)
    score = 1 - x.vector.cosine_distance(y.vector)
    q = (
        s.query(a.chunk, b.chunk, b.version, score, a.digest == b.digest)
        .select_from(a)
        .join(x, x.memory == a.id)
        .join(y, y.model == x.model)
        .join(b, b.id == y.memory)
        .filter(
            a.version == v.id,
            a.owner == owner,
            b.owner == owner,
            b.version.in_(ids),
            x.active,
            y.active,
            a.status == "Active",
            b.status == "Active",
        )
    )
    if m:
        q = q.filter(a.id == m.id)
    else:
        q = q.filter(a.position <= 10)
    return [
        {"chunk": c, "other": o, "version": k, "score": float(n), "exact": e}
        for c, o, k, n, e in q.order_by(score.desc()).limit(30)
    ]


def load(s, j):
    s.execute(text("SET LOCAL statement_timeout = '10s'"))
    d, v = s.get(Document, j.document), s.get(Version, j.version)
    m = s.get(Memory, j.memory) if j.memory else None
    snap = inputs(s, d, v, m)
    opts = j.config["settings"]
    c = s.get(Content, snap["extraction"]) if snap["extraction"] else None
    body = m.body if m else c.normalized if c else ""
    consistent = bool(
        c
        and sha(c.normalized) == c.normalized_sha256
        and sha(c.raw) == c.raw_sha256
        and (
            not m
            or (
                m.content == c.id
                and m.owner == d.owner
                and sha(body) == m.digest
                and c.normalized[m.start : m.end] == body
            )
        )
    )
    peers = []
    if set(j.config["codes"]) & {"duplicates", "conflict"}:
        for p, a, b, excerpt in candidates(s, d).add_columns(
            func.left(Content.normalized, 12000)
        ):
            peers.append(
                {
                    "id": p.id,
                    "number": p.number,
                    "file": p.sha256,
                    "digest": a.normalized_sha256,
                    "text": excerpt,
                    "scope": digest(b.tags)
                    if b.status == "Approved" and b.category == d.category
                    else None,
                }
            )
    semantic = vectors(s, v, m, [p["id"] for p in peers], d.owner)
    # Use existing semantic matches to prioritize deterministic claim checks.
    scores = {p["version"]: p["score"] for p in reversed(semantic)}
    peers.sort(key=lambda p: -scores.get(p["id"], -1))
    ctx = dict(
        **snap,
        settings=opts,
        profile=j.profile,
        consistent=consistent,
        text=body[: opts["characters"]],
        total=len(body),
        warnings=bool(c and c.info.get("warnings")),
        peers=peers,
        semantic=semantic,
    )
    return ctx, snap, v.storage_key


def file_hash(key):
    try:
        with storage.path(key).open("rb") as stream:
            return fingerprint(stream)
    except OSError:
        return None


def work(key, lease):
    start = time.monotonic()
    with Session() as s:
        j = s.get(Scan, key)
        if not j or j.lease != lease:
            return
        ctx, snap, path = load(s, j)
        cfg = j.config

    def pulse(code, n):
        with Session.begin() as s:
            active = locked(s, key, lease)
            if not active:
                raise InterruptedError
            active.progress = n
            active.stage = code

    ctx["actual"] = file_hash(path)
    items, runs, risk = inspect(ctx, cfg, pulse)
    pulse("Verifying inputs", 95)
    actual = file_hash(path)
    with Session.begin() as s:
        d = s.query(Document).filter_by(id=j.document).with_for_update().first()
        j = locked(s, key, lease)
        if not j or not d:
            return
        v = s.get(Version, j.version)
        m = s.get(Memory, j.memory) if j.memory else None
        if (
            actual != ctx["actual"]
            or j.signature != digest(snap)
            or inputs(s, d, v, m) != snap
            or revision(settings(s), rules(s)) != j.revision
            or current(s, d.id).id != cfg["current"]
        ):
            finish(s, j, "Superseded")
            s.flush()
            if current(s, d.id).id == v.id and not m and settings(s)["automatic"]:
                enqueue(s, d, v, trigger="Inputs changed")
            return
        if (
            actual != v.sha256
            or not actual
            or (snap["extraction"] and not ctx["consistent"] and not m)
        ):
            v.blocked = True
            v.integrity = (
                "File Missing"
                if not actual
                else "Mismatch"
                if actual != v.sha256
                else "Check Failed"
            )
            s.add(
                Check(
                    version=v.id,
                    calculated=actual,
                    baseline=v.sha256,
                    result=v.integrity,
                )
            )
            from app.services.memory import block

            block(s, v, None, "Security integrity restriction")
        partial = risk["score"] is None
        result = Result(
            job=j.id,
            snapshot=dict(**snap, actual=actual),
            coverage="Partial" if partial else "Complete",
            duration_ms=round((time.monotonic() - start) * 1000),
            **risk,
        )
        s.add(result)
        s.flush()
        s.add_all(Run(result=result.id, **r) for r in runs)
        for item in items:
            loc = item["location"]
            if "start" in loc:
                pos = loc["start"] + (m.start if m else 0)
                section = (
                    s.query(Section)
                    .filter(
                        Section.content == snap["extraction"],
                        Section.start <= pos,
                        Section.end > pos,
                    )
                    .first()
                )
                if section:
                    loc.update(section=section.position, page=section.page)
                chunk = (
                    s.query(Chunk)
                    .filter(
                        Chunk.content == snap["extraction"],
                        Chunk.start <= pos,
                        Chunk.end > pos,
                    )
                    .order_by(Chunk.position)
                    .first()
                )
                if chunk:
                    loc["chunk"] = m.chunk if m else chunk.id
            s.add(Finding(result=result.id, **item))
        s.flush()
        if (
            j.expires <= now()
            or (now() - j.started).total_seconds() > cfg["settings"]["timeout"]
        ):
            raise TimeoutError
        j.progress = 100
        finish(s, j, "Partial" if partial else "Completed")
        if settings(s)["notifications"] and any(
            f["severity"] in ("High", "Critical") for f in items
        ):
            notify(s, d.owner, "High or critical finding requires attention", d.id)
        if not m:
            v.scan = risk["verdict"]
            if current(s, d.id).id == v.id:
                d.scan = v.scan
        after = decision(s, d, v)
        if after["mode"] == "Enforce" and after["allowed"]:
            log(s, None, "Security eligibility restored", "Scanner", d.id)
            if settings(s)["notifications"]:
                notify(
                    s,
                    d.owner,
                    "Scanner requirements met. Existing access controls still apply.",
                    d.id,
                )
        if after["allowed"] and v.review == "Approved":
            from app.services.memory import automatic

            automatic(s, d, v)


def run_child(key, lease):
    try:
        work(key, lease)
    except Exception:  # noqa: BLE001 - supervisor retries without logging input data
        print("Scanner attempt interrupted", flush=True)


def main():
    stopping = False

    def stop(*args):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    with Session.begin() as s:
        w = Worker(heartbeat=now())
        s.add(w)
        s.flush()
        wid = w.id
    running = {}
    while not stopping or running:
        try:
            with Session.begin() as s:
                s.get(Worker, wid).heartbeat = now()
                for key, (proc, lease, deadline) in list(running.items()):
                    j = locked(s, key, lease)
                    if not j or not proc.is_alive() or time.monotonic() > deadline:
                        if proc.is_alive():
                            proc.terminate()
                        proc.join(1)
                        if j:
                            retry(s, j)
                        del running[key]
                    else:
                        j.heartbeat = now()
                        j.expires = now() + timedelta(seconds=40)
            if not stopping and (job := claim(wid)):
                key, lease, timeout = job
                p = Process(target=run_child, args=(key, lease))
                p.start()
                running[key] = (p, lease, time.monotonic() + timeout)
        except Exception:  # noqa: BLE001 - recover supervisor without exposing inputs
            print("Scanner temporarily unavailable", flush=True)
        time.sleep(1 if running else 3)


if __name__ == "__main__":
    main()
