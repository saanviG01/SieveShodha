"""Leased, restartable jobs. No vectors become visible until final publication."""

import time
from datetime import timedelta
from uuid import uuid4

from sqlalchemy.dialects.postgresql import insert

from app.common import notify
from app.db import Chunk, Content, Document, Section, Session, User, Version, now
from app.memory_db import Generation, Memory, Model, Task
from app.services.embeddings import MODEL, REV, MiniLM
from app.services.fingerprint import sha
from app.services.memory import eligibility, event, provenance


def pulse(model=None, loaded=False):
    with Session.begin() as s:
        values = dict(
            status="Ready" if model else "Unavailable",
            heartbeat=now(),
            info=model.info if model else dict(model=MODEL, revision=REV),
        )
        if loaded:
            values["loaded"] = now()
        from app.memory_db import Retrieval
        from app.services.memory import policy

        s.query(Retrieval).filter(
            Retrieval.created < now() - timedelta(days=policy(s).retention_days)
        ).delete(synchronize_session=False)
        s.execute(
            insert(Model)
            .values(revision=REV, **values)
            .on_conflict_do_update(index_elements=["revision"], set_=values)
        )


def claim():
    with Session.begin() as s:
        j = (
            s.query(Task)
            .filter(
                ((Task.status == "Queued") & (Task.due <= now()))
                | (
                    (Task.status == "Processing")
                    & (Task.heartbeat < now() - timedelta(minutes=3))
                )
            )
            .order_by(Task.due)
            .with_for_update(skip_locked=True)
            .first()
        )
        if not j:
            return
        if j.status == "Processing" and j.attempts > j.settings["retries"]:
            finish(
                s,
                j,
                s.get(Document, s.get(Version, j.version).document),
                "Failed",
                "Worker timeout",
            )
            return
        if not j.attempts:
            notify(
                s,
                j.owner,
                "Memory generation started",
                s.get(Version, j.version).document,
            )
        j.started = j.heartbeat = now()
        j.status = "Processing"
        j.stage = "Segmenting"
        j.lease = str(uuid4())
        j.attempts += 1
        j.done = 0
        event(
            s,
            s.get(Document, s.get(Version, j.version).document),
            j.requester,
            "Embedding started",
            j=j,
        )
        return j.id, j.lease


def locked(s, key, lease):
    return (
        s.query(Task)
        .filter_by(id=key, lease=lease, status="Processing")
        .with_for_update()
        .first()
    )


def check(s, j, publish=False):
    v = s.get(Version, j.version)
    d = s.query(Document).filter_by(id=v.document).with_for_update().one()
    u = s.get(User, j.requester)
    e = eligibility(s, d, v)
    from .services.firewall import Batch

    batch = Batch(s, u, [d.id], maintenance=True)
    for op in (
        "MEMORY_REGENERATE" if j.settings.get("force") else "MEMORY_CREATE",
        "EMBEDDING_CREATE",
        *(["EMBEDDING_PUBLISH"] if publish else []),
    ):
        if batch.evaluate(d, v, op, j.settings["kind"], check=e)["enforced"] != "ALLOW":
            s.commit()
            raise PermissionError()
    if (
        not u.active
        or not (u.admin or u.id == d.owner)
        or j.owner != d.owner
        or e["content"] != j.content
        or not e["eligible"]
        or j.settings["revision"] != REV
    ):
        raise PermissionError()
    return d, v


def finish(s, j, d, status, message):
    j.status = status
    j.stage = message
    j.finished = now()
    event(s, d, j.requester, message, j=j)
    notify(s, d.owner, message, d.id)


def work(model, key, lease):
    try:
        if not model:
            raise FileNotFoundError()
        with Session.begin() as s:
            j = locked(s, key, lease)
            if not j:
                return
            check(s, j)
            q = s.query(Chunk).filter_by(content=j.content)
            if j.settings["chunk"]:
                q = q.filter_by(id=j.settings["chunk"])
            chunks = q.order_by(Chunk.position).all()
            text = s.get(Content, j.content).normalized
            batch = j.settings["batch"]
        parts = []
        for c in chunks:
            if text[c.start : c.end] != c.body or sha(c.body) != c.sha256:
                raise PermissionError()
            for n, (a, b, body) in enumerate(model.segments(c.body)):
                parts.append((c, n, c.start + a, c.start + b, body))
        if not parts:
            raise ValueError()
        vectors = []
        for i in range(0, len(parts), batch):
            with Session.begin() as s:
                j = locked(s, key, lease)
                if not j:
                    return
                j.total = len(parts)
                j.done = i
                j.stage = "Encoding"
                j.heartbeat = now()
            vectors.extend(model.encode([p[-1] for p in parts[i : i + batch]]))
        with Session.begin() as s:
            j = locked(s, key, lease)
            if not j:
                return
            d, v = check(s, j, True)
            registry = s.query(Model).filter_by(revision=REV).one()
            sections = (
                s.query(Section)
                .filter_by(content=j.content)
                .order_by(Section.start)
                .all()
            )
            from bisect import bisect_right

            starts = [r.start for r in sections]
            for old in s.query(Memory).filter(
                Memory.document == d.id,
                Memory.content != j.content,
                Memory.status.in_(["Active", "Inactive", "Blocked"]),
            ):
                old.status = "Superseded"
                event(s, d, j.requester, "Superseded", old, j)
            for (c, n, a, b, body), vector in zip(parts, vectors, strict=True):
                m = s.query(Memory).filter_by(chunk=c.id, segment=n).first()
                if not m:
                    source = provenance(s, d, v, c)
                    source["tokens"] = len(model.tok.encode(body, verbose=False))
                    source["words"] = len(body.split())
                    if sections:
                        first, last = [
                            sections[max(0, bisect_right(starts, x) - 1)]
                            for x in (a, b - 1)
                        ]
                        source.update(
                            first_page=first.page,
                            last_page=last.page,
                            first_section=first.position,
                            last_section=last.position,
                        )
                    m = Memory(
                        owner=d.owner,
                        document=d.id,
                        version=v.id,
                        content=j.content,
                        chunk=c.id,
                        position=c.position,
                        segment=n,
                        start=a,
                        end=b,
                        body=body,
                        digest=sha(body),
                        actor=j.requester,
                        provenance=source,
                        kind=j.settings["kind"],
                    )
                    s.add(m)
                    s.flush()
                    event(s, d, j.requester, "Created and activated", m, j)
                elif m.digest != sha(body) or m.owner != d.owner:
                    raise PermissionError()
                old = s.query(Generation).filter_by(memory=m.id, active=True).first()
                if old:
                    if not j.settings["force"]:
                        continue
                    old.active = False
                    s.flush()
                    event(s, d, j.requester, "Re-embedded", m, j)
                s.add(
                    Generation(
                        memory=m.id,
                        job=j.id,
                        model=registry.id,
                        number=old.number + 1 if old else 1,
                        vector=vector,
                    )
                )
            j.done = len(parts)
            finish(s, j, d, "Completed", "Memory generation completed")
    except Exception as exc:
        with Session.begin() as s:
            j = locked(s, key, lease)
            if not j:
                return
            d = s.get(Document, s.get(Version, j.version).document)
            if isinstance(exc, PermissionError):
                finish(s, j, d, "Failed", "Memory eligibility changed")
            elif j.attempts <= j.settings["retries"]:
                j.status = "Queued"
                j.stage = "Retry scheduled"
                j.due = now() + timedelta(seconds=5 * 2**j.attempts)
                event(s, d, j.requester, j.stage, j=j)
            else:
                finish(
                    s,
                    j,
                    d,
                    "Failed",
                    "Embedding model unavailable"
                    if not model
                    else "Embedding generation failed",
                )
        print("Embedding error", type(exc).__name__, flush=True)


def main():
    model = None
    last = 0
    while True:
        try:
            if time.monotonic() - last > 20:
                loaded = False
                if not model:
                    try:
                        model = MiniLM()
                        loaded = True
                    except Exception as exc:
                        print("Model unavailable", type(exc).__name__, flush=True)
                pulse(model, loaded)
                last = time.monotonic()
            job = claim()
            if job:
                work(model, *job)
            else:
                time.sleep(1)
        except Exception as exc:
            print("Worker unavailable", type(exc).__name__, flush=True)
            time.sleep(5)


if __name__ == "__main__":
    main()
