import re
from datetime import date, timedelta
from difflib import SequenceMatcher

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Response, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, or_

from .auth import DB, Admin, Me
from .catalog import job_data, published, version_data
from .common import ID, Page, Text, config, fields, get, name, own, page
from .db import (
    Audit,
    Check,
    Chunk,
    Content,
    Document,
    Job,
    Policy,
    Section,
    Stage,
    User,
    Version,
    now,
)
from .responses import FullVersion, JobPage, ProcessingJob, Reading, VersionRecord
from .services import versions as vs
from .services.policy import Limits, policy
from .storage import storage, validate
from .worker import finish


def throttle(s: DB, u: Me):
    if (
        s.query(Audit)
        .filter(
            Audit.actor == u.id,
            Audit.created > now() - timedelta(minutes=1),
            Audit.action.in_(
                [
                    "Processing requested",
                    "Integrity check requested",
                    "Processing retried",
                    "Document versions compared",
                ]
            ),
        )
        .count()
        >= 60
    ):
        raise HTTPException(429, "Please wait before requesting more work.")


router = APIRouter(tags=["Document processing"])
doc = "/documents/{key}"
base = doc + "/versions/{vid}"
jobs = "/processing/jobs"
limited = [Depends(throttle)]


def authorized(s, u, key, vid=None):
    get(s, Document, key, u)
    return vs.current(s, key, vid)


def log_view(s, u, v, label):
    vs.audit(s, u.id, v, label)
    s.commit()


@router.get("/settings/processing")
def limits(s: DB, u: Admin) -> Limits:
    row = policy(s)
    return row.data if row else Limits()


@router.put("/settings/processing")
def configure(body: Limits, s: DB, u: Admin) -> Limits:
    s.add(Policy(author=u.id, data=body.model_dump()))
    s.add(
        Audit(
            actor=u.id,
            action="Processing settings changed",
            resource="Application",
            description="New processing configuration",
        )
    )
    s.commit()
    return body


def versions(s, u):
    return own(s.query(Version).join(Document), Document, u)


@router.post("/documents/duplicates/check", dependencies=limited)
def check_duplicate(file: UploadFile, s: DB, u: Me) -> dict:
    data, _, _ = validate(file, config(s))
    match = vs.duplicate(s, u.id, vs.sha(data))
    if match:
        log_view(s, u, match, "Duplicate document detected")
    return dict(match=version_data(s, match) if match else None)


@router.get("/versions")
@router.get(doc + "/versions")
def history(
    s: DB,
    u: Me,
    key: ID = None,
    q: Text = "",
    by: Text = "",
    day: date | None = None,
    integrity: str = "",
    p: int = Query(1, ge=1),
    asc: bool = False,
) -> Page:
    query = versions(s, u)
    if key:
        get(s, Document, key, u)
        query = query.filter(Version.document == key)
    if q:
        query = query.filter(
            or_(
                Version.filename.icontains(q, autoescape=True),
                Document.title.icontains(q, autoescape=True),
                Version.provenance["source"]["name"].astext.icontains(
                    q, autoescape=True
                ),
            )
        )
    if by:
        query = query.join(User, User.id == Version.uploader).filter(
            User.name.icontains(by, autoescape=True)
        )
    if day:
        query = query.filter(func.date(Version.created) == day)
    if integrity:
        query = query.filter(Version.integrity == integrity)

    def render(v):
        check = (
            s.query(Check)
            .filter_by(version=v.id)
            .order_by(Check.created.desc())
            .first()
        )
        return dict(
            **version_data(s, v),
            title=s.get(Document, v.document).title,
            current=vs.current(s, v.document).id == v.id,
            check=fields(check) if check else None,
        )

    return page(
        query.order_by(Version.created if asc else Version.created.desc(), Version.id),
        p,
        render,
    )


@router.post(doc + "/versions", dependencies=limited, status_code=201)
def upload_version(
    key: ID,
    s: DB,
    u: Me,
    file: UploadFile,
    notes: Text = Form(""),
    description: Text = Form(""),
    confirm: bool = Form(False),
) -> VersionRecord:
    data, kind, filename = validate(file, config(s))
    d = vs.document(s, u, key)
    s.query(User).filter_by(id=d.owner).with_for_update().one()
    return version_data(
        s,
        vs.append(
            s, d, u.id, data, kind, filename, notes, description, confirm=confirm
        ),
    )


@router.post(base + "/restore", dependencies=limited, status_code=201)
def restore(key: ID, vid: ID, s: DB, u: Me) -> VersionRecord:
    d = vs.document(s, u, key)
    v = vs.current(s, key, vid)
    if vs.verify(s, v, u.id).result != "Match":
        s.commit()
        raise HTTPException(
            409, "Cannot restore a version without a matching baseline."
        )
    with storage.path(v.storage_key).open("rb") as stream:
        data = stream.read(v.size + 1)
    if vs.sha(data) != v.sha256:
        raise HTTPException(409, "File changed.")
    return version_data(
        s,
        vs.append(
            s,
            d,
            u.id,
            data,
            v.kind,
            v.filename,
            f"Restored from v{v.number}",
            v.description,
            restore=v,
        ),
    )


@router.get(base + "/download")
def download(key: ID, vid: ID, s: DB, u: Me):
    v = authorized(s, u, key, vid)
    path = storage.path(v.storage_key)
    if not path.is_file():
        raise HTTPException(404, "File unavailable.")
    log_view(s, u, v, "Historical version downloaded")
    return FileResponse(path, media_type=v.mime, filename=v.filename)


def content_row(s, v):
    c = published(s, v)
    if not c:
        raise HTTPException(409, "No extraction available yet.")
    return c


@router.get(doc + "/versions/compare", dependencies=limited)
def compare(key: ID, left: ID, right: ID, s: DB, u: Me) -> dict:
    a, b = [authorized(s, u, key, i) for i in (left, right)]
    ca, cb = [content_row(s, v) for v in (a, b)]
    if max(ca.characters, cb.characters) > 300000:
        raise HTTPException(
            413, "Comparison is limited to 300,000 characters per version."
        )
    x, y = ca.normalized.splitlines(), cb.normalized.splitlines()
    if max(len(x), len(y)) > 6000:
        raise HTTPException(413, "Comparison is limited to 6,000 lines.")
    rows = [
        dict(kind=t, left=x[i:j], right=y[k:l])
        for t, i, j, k, l in SequenceMatcher(None, x, y).get_opcodes()
    ]
    log_view(s, u, b, "Document versions compared")
    return dict(
        left=version_data(s, a, True), right=version_data(s, b, True), rows=rows
    )


@router.get(doc + "/metadata")
@router.get(doc + "/processing-status")
@router.get(doc + "/integrity")
@router.get(base)
def version(key: ID, s: DB, u: Me, vid: ID = None) -> FullVersion:
    return version_data(s, authorized(s, u, key, vid), True)


@router.get(doc + "/provenance")
@router.get(doc + "/provenance/graph")
def provenance(key: ID, s: DB, u: Me, vid: ID = None) -> FullVersion:
    v = authorized(s, u, key, vid)
    log_view(s, u, v, "Provenance viewed")
    return version_data(s, v, True)


@router.get(doc + "/duplicates")
def duplicates(key: ID, s: DB, u: Me, vid: ID = None, p: int = Query(1, ge=1)) -> Page:
    v = authorized(s, u, key, vid)
    c = published(s, v)
    cond = Version.sha256 == v.sha256 if v.sha256 else False
    if c and c.characters:
        cond = or_(
            cond,
            Version.id.in_(
                s.query(Content.version).filter_by(
                    active=True, normalized_sha256=c.normalized_sha256
                )
            ),
        )
    return page(
        versions(s, u)
        .filter(Version.id != v.id, cond)
        .order_by(Version.created.desc()),
        p,
        lambda r: dict(
            **version_data(s, r),
            match="File" if r.sha256 == v.sha256 else "Normalized text",
        ),
    )


@router.get(doc + "/content")
@router.get(doc + "/content/search")
@router.get(base + "/content")
def content(
    key: ID,
    s: DB,
    u: Me,
    vid: ID = None,
    raw: bool = False,
    offset: int = Query(0, ge=0),
    q: str = Query("", max_length=256),
    match: int = 0,
    number: int = Query(0, ge=0),
) -> Reading:
    v = authorized(s, u, key, vid)
    c = content_row(s, v)
    body = c.raw if raw else c.normalized
    limit = len(body)
    if number and not q:
        section = (
            s.query(Section)
            .filter_by(content=c.id, page=number)
            .order_by(Section.position)
            .first()
        )
        if not section:
            raise HTTPException(404, "Page unavailable.")
        last = (
            s.query(Section)
            .filter_by(content=c.id, page=number)
            .order_by(Section.position.desc())
            .first()
        )
        offset = max(offset, section.raw_start if raw else section.start)
        limit = last.raw_end if raw else last.end
    start = offset
    count = 0
    hit = None
    if q:
        pattern = re.compile(re.escape(q), re.I)
        for m in pattern.finditer(body):
            if count == match:
                hit = m.start()
            count += 1
        if count and hit is None:
            hit = next(
                m.start()
                for i, m in enumerate(pattern.finditer(body))
                if i == match % count
            )
        if hit is not None:
            start = max(0, hit - 250)
    log_view(s, u, v, "Extracted content viewed")
    return dict(
        text=body[start : min(start + 10000, limit)],
        page_end=limit,
        start=start,
        length=len(body),
        matches=count,
        hit=hit,
    )


@router.get(doc + "/content/download")
def export(key: ID, s: DB, u: Me, vid: ID = None, raw: bool = False):
    v = authorized(s, u, key, vid)
    c = content_row(s, v)
    log_view(s, u, v, "Extracted content downloaded")
    return Response(
        c.raw if raw else c.normalized,
        media_type="text/plain",
        headers={"Content-Disposition": 'attachment; filename="extraction.txt"'},
    )


@router.get(doc + "/sections")
def sections(key: ID, s: DB, u: Me, vid: ID = None, p: int = Query(1, ge=1)) -> Page:
    c = content_row(s, authorized(s, u, key, vid))
    return page(
        s.query(Section).filter_by(content=c.id).order_by(Section.position), p, fields
    )


@router.get(doc + "/chunks")
@router.get(doc + "/chunks/{cid}")
@router.get(base + "/chunks")
def chunks(
    key: ID,
    s: DB,
    u: Me,
    vid: ID = None,
    cid: ID = None,
    q: Text = "",
    number: int = Query(0, ge=0),
    p: int = Query(1, ge=1),
) -> Page:
    v = authorized(s, u, key, vid)
    c = content_row(s, v)
    query = s.query(Chunk).filter_by(content=c.id)
    if cid:
        query = query.filter_by(id=cid)
        if not query.first():
            raise HTTPException(404, "Chunk unavailable.")
    if q:
        query = query.filter(Chunk.body.icontains(q, autoescape=True))
    if number:
        query = query.filter(Chunk.first_page <= number, Chunk.last_page >= number)
    log_view(s, u, v, "Document chunks viewed")
    return page(
        query.order_by(Chunk.position),
        p,
        lambda r: dict(
            **fields(r),
            characters=len(r.body),
            version=v.id,
            document=key,
            source=(v.provenance.get("source") or {}).get("name"),
            job=c.job,
            configuration=s.get(Job, c.job).settings,
        ),
    )


@router.post(doc + "/integrity/verify", dependencies=limited)
def verify(key: ID, s: DB, u: Me, vid: ID = None) -> dict:
    v = authorized(s, u, key, vid)
    check = vs.verify(s, v, u.id)
    s.commit()
    return fields(check)


@router.get(doc + "/integrity/history")
def checks(key: ID, s: DB, u: Me, vid: ID = None, p: int = Query(1, ge=1)) -> Page:
    v = authorized(s, u, key, vid)
    return page(
        s.query(Check).filter_by(version=v.id).order_by(Check.created.desc()),
        p,
        lambda r: dict(**fields(r), by=name(s, r.actor) if r.actor else "Worker"),
    )


@router.post(doc + "/process", dependencies=limited)
@router.post(doc + "/reprocess", dependencies=limited)
def process(key: ID, s: DB, u: Me, vid: ID = None) -> ProcessingJob:
    vs.document(s, u, key)
    v = vs.current(s, key, vid)
    j = (
        s.query(Job)
        .filter_by(version=v.id, status="Queued", stage="Awaiting start")
        .with_for_update()
        .first()
    )
    if j:
        j.stage = "Waiting"
        vs.audit(s, u.id, v, "Processing released", j)
    else:
        j = vs.enqueue(s, v, u.id, "Reprocess")
    s.commit()
    return job_data(s, j)


def visible_jobs(s, u):
    return own(s.query(Job).join(Version).join(Document), Document, u)


@router.get(doc + "/processing-history")
@router.get(jobs)
def queue(
    s: DB,
    u: Me,
    key: ID = None,
    vid: ID = None,
    q: Text = "",
    by: Text = "",
    day: date | None = None,
    status: str = "",
    kind: str = "",
    asc: bool = False,
    p: int = Query(1, ge=1),
) -> JobPage:
    rows = visible_jobs(s, u)
    if key:
        get(s, Document, key, u)
        rows = rows.filter(Version.document == key)
        if vid:
            authorized(s, u, key, vid)
    if vid:
        rows = rows.filter(Job.version == vid)
    if by:
        rows = rows.join(User, User.id == Job.requester).filter(
            User.name.icontains(by, autoescape=True)
        )
    if q:
        rows = rows.filter(
            or_(
                Version.filename.icontains(q, autoescape=True),
                Document.title.icontains(q, autoescape=True),
            )
        )
    if status:
        rows = rows.filter(Job.status == status)
    if kind:
        rows = rows.filter(Job.kind == kind)
    if day:
        rows = rows.filter(func.date(Job.created) == day)
    return page(
        rows.order_by(Job.created if asc else Job.created.desc(), Job.id),
        p,
        lambda j: job_data(s, j),
    )


def job(s, u, jid, lock=False):
    query = visible_jobs(s, u).filter(Job.id == jid)
    j = (query.with_for_update(of=Job) if lock else query).first()
    if not j:
        raise HTTPException(404, "Job unavailable.")
    return j


@router.get(jobs + "/{jid}")
def detail(jid: ID, s: DB, u: Me) -> ProcessingJob:
    return job_data(s, job(s, u, jid))


@router.get(jobs + "/{jid}/events")
def stages(jid: ID, s: DB, u: Me, p: int = Query(1, ge=1)) -> Page:
    job(s, u, jid)
    return page(s.query(Stage).filter_by(job=jid).order_by(Stage.created), p, fields)


@router.post(jobs + "/{jid}/cancel")
def cancel(jid: ID, s: DB, u: Me) -> ProcessingJob:
    j = job(s, u, jid, True)
    if j.status not in vs.ACTIVE:
        raise HTTPException(409, "Job already finished.")
    j.cancel = True
    vs.audit(s, u.id, s.get(Version, j.version), "Cancellation requested", j)
    if j.status == "Queued":
        finish(s, j, "Cancelled")
    s.commit()
    return job_data(s, j)


@router.post(jobs + "/{jid}/retry", dependencies=limited)
def retry(jid: ID, s: DB, u: Me) -> ProcessingJob:
    old = job(s, u, jid)
    if old.status not in ("Cancelled", "Failed"):
        raise HTTPException(409, "Retry unavailable.")
    v = s.get(Version, old.version)
    vs.document(s, u, v.document)
    j = vs.enqueue(s, v, u.id, "Retry")
    s.commit()
    return job_data(s, j)


@router.get("/processing/statistics")
def totals(s: DB, u: Me) -> dict:
    return dict(
        visible_jobs(s, u)
        .with_entities(Job.status, func.count())
        .group_by(Job.status)
        .all()
    )


@router.get("/dashboard/processing")
@router.get("/dashboard/versions")
@router.get("/dashboard/integrity")
def stats(s: DB, u: Me, days: int = Query(30, ge=1, le=90)) -> dict:
    since = now().date() - timedelta(days=days - 1)
    all_versions = versions(s, u)
    current = all_versions.filter(vs.latest())
    results = current.join(Content, Content.version == Version.id).filter(
        Content.active
    )
    counts = results.with_entities(
        func.sum(Content.words), func.sum(Content.chunks)
    ).one()
    queue = visible_jobs(s, u)
    failed = queue.filter(Job.status == "Failed", Job.finished >= since)
    checks = own(s.query(Check).join(Version).join(Document), Document, u)
    day = func.date(Content.created)
    timeline = [
        dict(day=str(d), documents=n, words=w, chunks=c)
        for d, n, w, c in results.filter(Content.created >= since)
        .with_entities(
            day, func.count(), func.sum(Content.words), func.sum(Content.chunks)
        )
        .group_by(day)
        .order_by(day)
    ]

    def recent(q):
        return [job_data(s, j) for j in q.order_by(Job.created.desc()).limit(5)]

    return dict(
        versions=all_versions.count(),
        storage=all_versions.with_entities(func.sum(Version.size)).scalar() or 0,
        words=counts[0] or 0,
        chunks=counts[1] or 0,
        attention=all_versions.filter(
            Version.integrity.in_(["Mismatch", "File Missing", "Check Failed"])
        ).count(),
        statuses=dict(
            current.with_entities(Version.processing, func.count())
            .group_by(Version.processing)
            .all()
        ),
        failures=dict(
            failed.with_entities(Job.error, func.count()).group_by(Job.error).all()
        ),
        timeline=timeline,
        active=recent(queue.filter(Job.status.in_(vs.ACTIVE))),
        failed=recent(failed),
        processed=[
            version_data(s, v)
            for v in results.order_by(Content.created.desc()).limit(5)
        ],
        changes=[
            version_data(s, v)
            for v in all_versions.order_by(Version.created.desc()).limit(5)
        ],
        checks=[
            dict(**version_data(s, s.get(Version, r.version)), result=r.result)
            for r in checks.order_by(Check.created.desc()).limit(5)
        ],
    )
