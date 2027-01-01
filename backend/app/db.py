import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    create_engine,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, deferred, sessionmaker
from sqlalchemy.orm import mapped_column as col

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


def now():
    return datetime.now(timezone.utc)


url = (
    os.getenv("DATABASE_URL")
    or f"postgresql+psycopg://sieve:{os.environ['POSTGRES_PASSWORD']}@127.0.0.1:{os.getenv('POSTGRES_PORT', '5432')}/sieve"
)
engine = create_engine(url, pool_pre_ping=True, hide_parameters=True)
Session = sessionmaker(engine, expire_on_commit=False)


def db():
    with Session() as s:
        from fastapi import HTTPException

        try:
            yield s
            if s.info.get("audit_pending"):
                s.commit()
        except HTTPException:
            # Roll back the operation before independently recording a refused attempt.
            records = s.info.get("firewall_records", [])
            if records:
                from .firewall_db import Match, Decision

                refusals = [
                    (row, links) for row, links in records if row.enforced != "ALLOW"
                ]
                s.rollback()
                for row, links in refusals:
                    if not s.get(Decision, row.id):
                        s.add(row)
                        s.flush()
                        s.add_all(
                            [Match(decision=row.id, rule=k, effect=e) for k, e in links]
                        )
                s.commit()
            raise


class Base(DeclarativeBase):
    id = col(Uuid(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4()))
    created = col(DateTime(timezone=True), default=now, index=True, nullable=False)
    updated = col(DateTime(timezone=True), default=now, onupdate=now, nullable=False)


def fk(table="users", optional=False):
    return col(ForeignKey(table + ".id"), index=True, nullable=optional)


def field(default=""):
    return col(String, nullable=False, default=default)


class User(Base):
    __tablename__ = "users"
    name = field()
    email = col(String, unique=True, nullable=False)
    password = field()
    admin = col(Boolean, default=False, nullable=False)
    active = col(Boolean, default=True, nullable=False)
    last_login = col(DateTime(timezone=True))


class Source(Base):
    details = col(JSONB)
    __tablename__ = "knowledge_sources"
    owner = fk()
    name = field()
    description = field()
    notes = field()
    verifier = fk(optional=True)
    verified_at = col(DateTime(timezone=True))
    __table_args__ = (UniqueConstraint("owner", "name"),)


class Document(Base):
    __tablename__ = "documents"
    owner = fk()
    source = fk("knowledge_sources", True)
    filename = field()
    title = field()
    description = field()
    category = field("Other")
    tags = field()
    kind = field()
    size = col(Integer, nullable=False)
    status = field("Pending")
    scan = field("Not Scanned")
    __table_args__ = (
        CheckConstraint("size>0"),
        CheckConstraint("status in ('Pending','Approved','Rejected')"),
        Index("doc_owner_date", "owner", "created"),
    )


class Review(Base):
    version = fk("document_versions", True)
    __tablename__ = "document_reviews"
    document = col(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False
    )
    reviewer = fk()
    status = field()
    comments = field()


class Audit(Base):
    version = col(Uuid(as_uuid=False))
    job = col(Uuid(as_uuid=False))
    __tablename__ = "audit_logs"
    actor = fk(optional=True)
    action = col(String, index=True, nullable=False)
    resource = field()
    target = col(Uuid(as_uuid=False), index=True)
    outcome = field("Success")
    description = field()


class Preference(Base):
    __tablename__ = "user_settings"
    owner = fk()
    data = col(JSON, nullable=False)
    __table_args__ = (UniqueConstraint("owner"),)


class Config(Base):
    __tablename__ = "application_settings"
    key = col(String, unique=True, default="global", nullable=False)
    data = col(JSON, nullable=False)


class Login(Base):
    __tablename__ = "refresh_sessions"
    owner = fk()
    digest = field()
    expires = col(DateTime(timezone=True), nullable=False, index=True)
    remember = col(Boolean, nullable=False)


class Notice(Base):
    document = col(Uuid(as_uuid=False))
    job = col(Uuid(as_uuid=False))
    __tablename__ = "notifications"
    owner = fk()
    message = field()
    read = col(Boolean, default=False, nullable=False)


def log(s, u, action, resource="Account", target=None, outcome="Success"):
    s.add(
        Audit(
            actor=u.id if u else None,
            action=action,
            resource=resource,
            target=target or (u.id if u else None),
            outcome=outcome,
            description=f"{resource} · {action}",
        )
    )


def child(table):
    return col(
        ForeignKey(table + ".id", ondelete="CASCADE"), index=True, nullable=False
    )


class Version(Base):
    __tablename__ = "document_versions"
    document = child("documents")
    number = col(Integer, nullable=False)
    storage_key = col(Uuid(as_uuid=False), unique=True, nullable=False)
    filename = field()
    kind = field()
    mime = field()
    size = col(Integer, nullable=False)
    sha256 = col(String, index=True)
    fingerprinted = col(DateTime(timezone=True))
    uploader = fk()
    description = field()
    notes = field()
    processing = field("Queued")
    review = field("Pending")
    scan = field("Not Scanned")
    integrity = field("Not Checked")
    blocked = col(Boolean, nullable=False, default=False)
    restored = fk("document_versions", True)
    provenance = col(JSONB, nullable=False)
    __table_args__ = (
        UniqueConstraint("document", "number"),
        CheckConstraint("number>0 AND size>0"),
        Index("version_state", "processing", "integrity"),
    )


class Policy(Base):
    __tablename__ = "processing_configurations"
    author = fk()
    data = col(JSONB, nullable=False)


class Job(Base):
    __tablename__ = "processing_jobs"
    version = child("document_versions")
    requester = fk(optional=True)
    kind = field()
    status = field("Queued")
    stage = field("Waiting")
    attempts = col(Integer, default=0, nullable=False)
    lease = col(Uuid(as_uuid=False))
    heartbeat = col(DateTime(timezone=True))
    due = col(DateTime(timezone=True), default=now, nullable=False)
    started = col(DateTime(timezone=True))
    finished = col(DateTime(timezone=True))
    cancel = col(Boolean, default=False, nullable=False)
    error = field()
    settings = col(JSONB, nullable=False)
    __table_args__ = (
        Index("claim_due", "status", "due"),
        Index(
            "one_active",
            "version",
            unique=True,
            postgresql_where=text("status IN ('Queued','Processing')"),
        ),
    )


class Stage(Base):
    __tablename__ = "processing_events"
    job = child("processing_jobs")
    message = field()


class Content(Base):
    __tablename__ = "extracted_contents"
    version = child("document_versions")
    job = child("processing_jobs")
    raw = deferred(field())
    normalized = deferred(field())
    raw_sha256 = field()
    normalized_sha256 = col(String, index=True, nullable=False)
    info = col(JSONB, nullable=False)
    words = col(Integer, nullable=False)
    characters = col(Integer, nullable=False)
    chunks = col(Integer, nullable=False)
    active = col(Boolean, default=True, nullable=False)
    __table_args__ = (
        UniqueConstraint("job"),
        Index("published", "version", unique=True, postgresql_where=text("active")),
    )


class Section(Base):
    __tablename__ = "document_sections"
    content = child("extracted_contents")
    position = col(Integer, nullable=False)
    page = col(Integer)
    heading = field()
    kind = field()
    start = col(Integer, nullable=False)
    end = col(Integer, nullable=False)
    raw_start = col(Integer, nullable=False)
    raw_end = col(Integer, nullable=False)
    __table_args__ = (UniqueConstraint("content", "position"),)


class Chunk(Base):
    __tablename__ = "document_chunks"
    content = child("extracted_contents")
    position = col(Integer, nullable=False)
    body = field()
    sha256 = field()
    tokens = col(Integer, nullable=False)
    words = col(Integer, nullable=False)
    start = col(Integer, nullable=False)
    end = col(Integer, nullable=False)
    first_page = col(Integer)
    last_page = col(Integer)
    first_section = col(Integer, nullable=False)
    last_section = col(Integer, nullable=False)
    heading = field()
    __table_args__ = (
        UniqueConstraint("content", "position"),
        CheckConstraint('"end">start AND tokens>0'),
    )


class Check(Base):
    __tablename__ = "integrity_checks"
    version = child("document_versions")
    actor = fk(optional=True)
    baseline = col(String)
    calculated = col(String)
    result = field()
