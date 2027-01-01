"""Public projections. Never include private storage identifiers or worker leases."""

from sqlalchemy import exists, select
from sqlalchemy.orm import aliased

from .common import fields, name
from .db import Check, Content, Document, Job, Version


def duplicate_filter():
    other, doc = aliased(Version), aliased(Document)
    c, c2 = aliased(Content), aliased(Content)
    return exists(
        select(other.id)
        .join(doc, doc.id == other.document)
        .where(
            doc.owner == Document.owner,
            other.id != Version.id,
            (other.sha256 == Version.sha256)
            | exists(
                select(c.id)
                .join(c2, c2.normalized_sha256 == c.normalized_sha256)
                .where(
                    c.active,
                    c2.active,
                    c.characters > 0,
                    c.version == Version.id,
                    c2.version == other.id,
                )
                .correlate(Version, other)
            ),
        )
        .correlate(Document, Version)
    )


def published(s, v):
    return s.query(Content).filter_by(version=v.id, active=True).first()


def version_data(s, v, full=False):
    from .services.security.eligibility import decision

    data = fields(v)
    data["scan"] = decision(s, s.get(Document, v.document), v)["status"]
    del data["storage_key"]
    data.update(
        by=name(s, v.uploader),
        algorithm="SHA-256",
        source_name=(v.provenance.get("source") or {}).get("name", ""),
    )
    c = published(s, v)
    if c:
        data.update(
            words=c.words,
            characters=c.characters,
            chunks=c.chunks,
            pages=c.info["pages"],
            extraction=c.id,
            processed=c.created,
        )
    if full:
        check = (
            s.query(Check)
            .filter_by(version=v.id)
            .order_by(Check.created.desc())
            .first()
        )
        data["check"] = fields(check) if check else None
        if c:
            data.update(
                info=c.info,
                raw_sha256=c.raw_sha256,
                normalized_sha256=c.normalized_sha256,
                job=c.job,
                settings=s.get(Job, c.job).settings,
            )
    else:
        data.pop("provenance")
    return data


def job_data(s, j):
    v = s.get(Version, j.version)
    data = fields(j)
    del data["lease"]
    return dict(
        **data,
        document=v.document,
        filename=v.filename,
        number=v.number,
        by=name(s, j.requester) if j.requester else "Backfill",
    )
