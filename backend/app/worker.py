"""PostgreSQL leases, isolated parsing and atomic result publication."""

import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import uuid4

import psutil
from sqlalchemy import insert, text

from .db import Chunk, Content, Document, Job, Section, Session, Stage, Version, now
from .services.fingerprint import sha
from .services.policy import settings
from .services.versions import audit, message, verify
from .storage import storage


def event(s, j, label):
    j.stage = label
    s.add(Stage(job=j.id, message=label))


def finish(s, j, state, error=""):
    v = s.get(Version, j.version)
    j.status = v.processing = state
    j.finished = now()
    j.error = error
    event(s, j, state)
    if error:
        s.add(Stage(job=j.id, message=error))
    audit(s, None, v, "Processing " + state, j, "Failure" if error else state)
    message(
        s, v, ("Retry · " if j.kind == "Retry" or j.attempts > 1 else "") + state, j
    )


def failure(s, j, error, retry):
    if j.cancel:
        finish(s, j, "Cancelled")
    elif retry and j.attempts <= j.settings["retries"]:
        j.status = s.get(Version, j.version).processing = "Queued"
        j.due = now() + timedelta(seconds=2**j.attempts)
        j.lease = None
        j.error = error
        event(s, j, "Retry scheduled")
        s.add(Stage(job=j.id, message=error))
        audit(s, None, s.get(Version, j.version), "Processing retried", j)
    else:
        finish(s, j, "Failed", error)


def claim(version=None):
    with Session.begin() as s:
        s.execute(text("SELECT pg_advisory_xact_lock(741329)"))
        for j in (
            s.query(Job)
            .filter(
                Job.status == "Processing",
                Job.heartbeat < now() - timedelta(seconds=45),
            )
            .with_for_update(skip_locked=True)
            .limit(10)
        ):
            failure(s, j, "Worker interrupted.", True)
        if (
            s.query(Job).filter_by(status="Processing").count()
            >= settings(s)["concurrency"]
        ):
            return
        query = s.query(Job)
        if version:
            query = query.filter_by(version=version)
        j = (
            query.filter(
                Job.status == "Queued", Job.due <= now(), Job.stage != "Awaiting start"
            )
            .order_by(Job.due)
            .with_for_update(skip_locked=True)
            .first()
        )
        if not j:
            return
        j.lease = str(uuid4())
        j.started = j.heartbeat = now()
        j.attempts += 1
        j.error = ""
        v = s.get(Version, j.version)
        j.status = v.processing = "Processing"
        event(s, j, "Validating file")
        audit(s, None, v, "Processing started", j)
        return j.id, j.lease


def locked(s, key, lease):
    return (
        s.query(Job)
        .filter_by(id=key, lease=lease, status="Processing")
        .with_for_update()
        .first()
    )


def pulse(key, lease, stage=None):
    with Session.begin() as s:
        j = locked(s, key, lease)
        if not j:
            return False
        if j.cancel:
            finish(s, j, "Cancelled")
            return False
        if stage:
            event(s, j, stage)
        j.heartbeat = now()
        return True


def publish(s, j, result):
    v = s.get(Version, j.version)
    parts = result.pop("sections")
    rows = result.pop("chunks")
    normalized = result["normalized"]
    event(s, j, "Chunks generated")
    previous = s.query(Content).filter_by(version=v.id, active=True).first()
    if previous and previous.characters and not normalized:
        return failure(s, j, "No extractable text. Previous result retained.", False)
    if previous:
        previous.active = False
        s.flush()
    c = Content(
        version=v.id,
        job=j.id,
        raw_sha256=sha(result["raw"]),
        normalized_sha256=sha(normalized),
        words=len(normalized.split()),
        characters=len(normalized),
        chunks=len(rows),
        **result,
    )
    s.add(c)
    s.flush()
    for model, items in [(Section, parts), (Chunk, rows)]:
        for i in range(0, len(items), 500):
            s.execute(
                insert(model), [dict(content=c.id, **row) for row in items[i : i + 500]]
            )
    if (
        normalized
        and s.query(Content)
        .join(Version)
        .join(Document)
        .filter(
            Document.owner == s.get(Document, v.document).owner,
            Content.active,
            Content.version != v.id,
            Content.normalized_sha256 == c.normalized_sha256,
        )
        .first()
    ):
        message(s, v, "Identical normalized text detected", j)
        audit(s, None, v, "Duplicate text detected", j)
    finish(s, j, "Partially Completed" if c.info["warnings"] else "Completed")
    from .services.security.eligibility import schedule

    schedule(
        s,
        s.get(Document, v.document),
        v,
        "New version" if v.number > 1 else "Automatic",
    )
    if v.review == "Approved":
        from .services.memory import automatic

        automatic(s, s.get(Document, v.document), v)


def parse(key, lease, data, kind, opts):
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in (
            "SYSTEMROOT",
            "WINDIR",
            "TEMP",
            "TMP",
            "PATH",
            "LANG",
            "USERPROFILE",
            "HOME",
        )
    }
    proc = subprocess.Popen(
        [sys.executable, "-m", "app.services.parser", kind, json.dumps(opts)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=env,
    )
    start = time.monotonic()
    try:
        with ThreadPoolExecutor(1) as pool:
            future = pool.submit(proc.communicate, data)
            try:
                last = start
                while not future.done():
                    time.sleep(0.2)
                    if proc.poll() is not None:
                        break
                    try:
                        if psutil.Process(proc.pid).memory_info().rss > 768 * 1024**2:
                            return {"error": "Memory limit exceeded."}
                    except psutil.NoSuchProcess:
                        break
                    if time.monotonic() - start > opts["seconds"]:
                        return {"error": "Processing timed out."}
                    if time.monotonic() - last > 2:
                        if not pulse(key, lease):
                            return
                        last = time.monotonic()
            finally:
                if not future.done() and proc.poll() is None:
                    proc.kill()
            output = future.result()[0]
            if proc.returncode:
                return {"error": "Parser stopped unexpectedly."}
            return json.loads(output.splitlines()[-1])
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait()


def work(key, lease):
    try:
        with Session.begin() as s:
            j = locked(s, key, lease)
            if not j:
                return
            v = s.get(Version, j.version)
            if j.cancel:
                return finish(s, j, "Cancelled")
            opts = j.settings
            if (
                opts["integrity"] == "Before processing"
                and verify(s, v, None).result != "Match"
            ):
                return failure(s, j, v.integrity, False)
            with storage.path(v.storage_key).open("rb") as stream:
                data = stream.read(v.size + 1)
            if sha(data) != v.sha256:
                verify(s, v, None)
                return failure(s, j, "File fingerprint changed.", False)
            event(s, j, "Extracting text")
        if not pulse(key, lease):
            return
        result = parse(key, lease, data, v.kind, opts)
        if not result:
            return
        with Session.begin() as s:
            j = locked(s, key, lease)
            if not j:
                return
            if j.cancel:
                return finish(s, j, "Cancelled")
            if "error" in result:
                return failure(s, j, result["error"], False)
            event(s, j, "Normalized")
            publish(s, j, result)
    except Exception as error:
        with Session.begin() as s:
            j = locked(s, key, lease)
            if j:
                if isinstance(error, FileNotFoundError):
                    verify(s, s.get(Version, j.version), None)
                failure(
                    s,
                    j,
                    "File missing."
                    if isinstance(error, FileNotFoundError)
                    else "Processing or storage unavailable.",
                    True,
                )


def main():
    with ThreadPoolExecutor(4) as pool:
        running = set()
        while True:
            try:
                for task in list(running):
                    if task.done():
                        running.remove(task)
                        task.result()
                job = claim() if len(running) < 4 else None
                if job:
                    running.add(pool.submit(work, *job))
                else:
                    time.sleep(2)
            except Exception:
                print("Worker unavailable. Retrying.", flush=True)
                time.sleep(5)


if __name__ == "__main__":
    main()
