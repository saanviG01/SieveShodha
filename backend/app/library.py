import uuid
from datetime import date
from typing import Literal

from fastapi import APIRouter, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, or_

from . import responses as out
from .auth import DB, Admin, Input, Me, Name, save
from .catalog import duplicate_filter, version_data
from .common import (
    ID,
    Category,
    Kind,
    State,
    Text,
    config,
    fields,
    get,
    name,
    notify,
    own,
    page,
)
from .db import Audit, Document, Review, Source, User, Version, log, now
from .processing import limited
from .services import versions as vs
from .storage import storage, validate

router = APIRouter(tags=["Knowledge"])


class Origin(Input):
    type: Literal[
        "Academic Paper",
        "Research Publication",
        "Official Website",
        "Government Document",
        "Organization Document",
        "Technical Documentation",
        "Internal Document",
        "Personal Document",
        "Other",
    ] = "Other"
    acquisition: Literal[
        "Manual Upload",
        "Organization Submission",
        "External Reference",
        "Internal Creation",
        "Other",
    ] = "Manual Upload"
    organization: Text = ""
    author: Text = ""
    publisher: Text = ""
    url: Text = ""
    published: date | None = None
    reference: Text = ""
    supporting: Text = ""


class SourceInput(Input):
    details: Origin | None = None
    name: Name
    description: Text = ""


class Verify(Input):
    notes: Name


@router.get("/sources")
def sources(s: DB, u: Me) -> list[out.SourceSummary]:
    count = func.count(Document.id)
    rows = (
        own(
            s.query(Source, count).outerjoin(Document, Document.source == Source.id),
            Source,
            u,
        )
        .group_by(Source.id)
        .order_by(Source.name)
    )
    return [
        dict(
            **fields(r),
            count=n,
            creator=name(s, r.owner),
            verified_by=name(s, r.verifier) if r.verifier else "",
        )
        for r, n in rows
    ]


@router.post("/sources", status_code=201, response_model=out.SourceRecord)
def create_source(body: SourceInput, s: DB, u: Me):
    r = Source(**body.model_dump(mode="json"), owner=u.id)
    s.add(r)

    r.id = str(uuid.uuid4())
    log(s, u, "Source created", "Source", r.id)
    save(s)
    return fields(r)


@router.patch("/sources/{key}", response_model=out.SourceRecord)
def edit_source(key: ID, body: SourceInput, s: DB, u: Me):
    r = get(s, Source, key, u)
    if body.details:
        r.details = body.details.model_dump(mode="json")
    if r.verifier:
        notify(s, r.owner, "Source verification cleared after edit.")
    r.name, r.description = body.name, body.description
    r.notes, r.verifier, r.verified_at = "", None, None
    from .services.memory import source_changed

    source_changed(s, r, u)
    log(s, u, "Source updated", "Source", key)
    save(s)
    return fields(r)


@router.post("/sources/{key}/verify", response_model=out.SourceRecord)
def verify(key: ID, body: Verify, s: DB, u: Admin):
    r = get(s, Source, key)
    r.notes, r.verifier, r.verified_at = body.notes, u.id, now()
    from .services.memory import source_changed

    source_changed(s, r, u)
    log(s, u, "Source verified manually", "Source", key)
    notify(s, r.owner, f"{r.name} was manually verified.")
    save(s)
    return fields(r)


@router.delete("/sources/{key}")
def delete_source(key: ID, s: DB, u: Me):
    r = get(s, Source, key, u)
    if s.query(Document).filter_by(source=key).first():
        raise HTTPException(409, "Remove linked documents first.")
    s.delete(r)
    log(s, u, "Source deleted", "Source", key)
    save(s)
    return {"ok": True}


class Metadata(Input):
    title: Text = ""
    description: Text = ""
    tags: Text = ""
    category: Category = "Other"
    source: ID | None = None


def metadata(s, owner, body, filename):
    if (
        body.source
        and not s.query(Source).filter_by(id=body.source, owner=owner).first()
    ):
        raise HTTPException(400, "Choose a source belonging to the document owner.")
    return {**body.model_dump(), "title": body.title.strip() or filename}


def summary(s, d):
    return dict(
        **fields(d),
        current=version_data(s, v)
        if (
            v := s.query(Version)
            .filter_by(document=d.id)
            .order_by(Version.number.desc())
            .first()
        )
        else None,
        uploader=name(s, d.owner),
        source_name=s.get(Source, d.source).name if d.source else "",
    )


@router.post(
    "/documents",
    dependencies=limited,
    status_code=201,
    response_model=out.DocumentSummary,
)
def upload(
    file: UploadFile,
    s: DB,
    u: Me,
    title: Text = Form(""),
    description: Text = Form(""),
    tags: Text = Form(""),
    category: Category = Form("Other"),
    source: ID | None = Form(None),
    confirm: bool = Form(False),
    notes: Text = Form(""),
):
    data, kind, filename = validate(file, config(s))
    body = Metadata(
        title=title,
        description=description,
        tags=tags,
        category=category,
        source=source or None,
    )
    s.query(User).filter_by(id=u.id).with_for_update().one()
    d = Document(
        owner=u.id,
        size=len(data),
        kind=kind,
        filename=filename,
        **metadata(s, u.id, body, filename),
    )
    s.add(d)
    s.flush()
    vs.append(s, d, u.id, data, kind, filename, notes, d.description, confirm=confirm)
    return summary(s, d)


@router.get("/documents")
def documents(
    s: DB,
    u: Me,
    q: str = "",
    kind: Kind | None = None,
    status: State | None = None,
    category: Category | None = None,
    source: ID | None = None,
    day: date | None = None,
    processing: str = "",
    integrity: str = "",
    multiple: bool | None = None,
    duplicate: bool | None = None,
    sort: str = "created",
    asc: bool = False,
    p: int = Query(1, ge=1),
) -> out.DocumentPage:
    query = own(s.query(Document), Document, u)
    if processing or integrity or multiple is not None or duplicate is not None:
        query = query.join(Version).filter(vs.latest())
        if processing:
            query = query.filter(Version.processing == processing)
        if integrity:
            query = query.filter(Version.integrity == integrity)
        if multiple is not None:
            query = query.filter((Version.number > 1) == multiple)
        if duplicate is not None:
            query = query.filter(duplicate_filter() == duplicate)
    if q:
        query = query.filter(
            or_(
                Document.title.icontains(q, autoescape=True),
                Document.filename.icontains(q, autoescape=True),
            )
        )
    for col, value in [
        (Document.kind, kind),
        (Document.category, category),
        (Document.status, status),
        (Document.source, source),
        (func.date(func.timezone("UTC", Document.created)), day),
    ]:
        if value:
            query = query.filter(col == value)
    if sort == "uploader":
        query = query.join(User, Document.owner == User.id)
        col = User.name
    else:
        col = getattr(
            Document,
            sort
            if sort in ("title", "kind", "category", "status", "size", "created")
            else "created",
        )
    return page(
        query.order_by(col if asc else col.desc(), Document.id),
        p,
        lambda d: summary(s, d),
    )


@router.get("/documents/{key}")
def details(key: ID, s: DB, u: Me) -> out.Details:
    d = get(s, Document, key, u)
    return dict(
        **summary(s, d),
        reviews=[
            dict(**fields(r), by=name(s, r.reviewer))
            for r in s.query(Review)
            .filter_by(document=key)
            .order_by(Review.created.desc())
        ],
        history=[
            dict(**fields(r), by=name(s, r.actor) if r.actor else "Worker")
            for r in s.query(Audit)
            .filter_by(target=key)
            .order_by(Audit.created.desc())
            .limit(100)
        ],
    )


@router.get("/documents/{key}/download")
def download(key: ID, s: DB, u: Me):
    get(s, Document, key, u)
    v = vs.current(s, key)
    path = storage.path(v.storage_key)
    if not path.is_file():
        raise HTTPException(404, "File unavailable.")
    vs.audit(s, u.id, v, "Document downloaded")
    save(s)
    return FileResponse(path, filename=v.filename, media_type=v.mime)


@router.patch("/documents/{key}", response_model=out.DocumentSummary)
def update(key: ID, body: Metadata, s: DB, u: Me):
    d = vs.document(s, u, key)
    for k, v in metadata(s, d.owner, body, d.filename).items():
        setattr(d, k, v)
    d.status = "Pending"
    v = vs.current(s, key)
    v.review = d.status
    from .services.memory import review_changed

    review_changed(s, d, v, u)
    vs.audit(s, u.id, v, "Metadata modified")
    save(s)
    return summary(s, d)


class Decision(Input):
    status: State
    comments: Text = ""


@router.post("/documents/{key}/review", response_model=out.DocumentSummary)
def review(key: ID, body: Decision, s: DB, u: Admin, vid: ID = None):
    d = vs.document(s, u, key)
    v = vs.current(s, key, vid)
    v.review = body.status
    if v.id == vs.current(s, key).id:
        d.status = body.status
    s.add(Review(version=v.id, document=key, reviewer=u.id, **body.model_dump()))
    from .services.memory import review_changed

    review_changed(s, d, v, u)
    vs.audit(s, u.id, v, "Review: " + v.review)
    vs.message(s, v, "Manual review: " + v.review)
    save(s)
    return summary(s, d)


@router.delete("/documents/{key}")
def remove(key: ID, s: DB, u: Me):
    d = vs.document(s, u, key)
    keys = [v.storage_key for v in s.query(Version).filter_by(document=key)]
    s.delete(d)
    log(s, u, "Document deleted", "Document", key)
    save(s)
    for k in keys:
        storage.remove(k)
    return {"ok": True}
