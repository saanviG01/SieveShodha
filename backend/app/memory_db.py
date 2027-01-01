from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import deferred
from sqlalchemy.orm import mapped_column as col

from .db import Base, child, field, fk, now


def instant():
    return col(DateTime(timezone=True))


class Model(Base):
    __tablename__ = "embedding_models"
    revision = col(unique=True, type_=String, nullable=False)
    info = col(JSONB, nullable=False)
    loaded = instant()
    heartbeat = instant()
    status = field("Unavailable")


class Settings(Base):
    __tablename__ = "embedding_configurations"
    author = fk()
    data = col(JSONB, nullable=False)


class Task(Base):
    __tablename__ = "embedding_jobs"
    version = child("document_versions")
    content = child("extracted_contents")
    owner = fk()
    requester = fk()
    status = field("Queued")
    stage = field("Waiting")
    attempts = col(Integer, default=0, nullable=False)
    lease = col(Uuid(as_uuid=False))
    heartbeat = instant()
    started = instant()
    finished = instant()
    due = col(DateTime(timezone=True), default=now, nullable=False)
    done = col(Integer, default=0)
    total = col(Integer, default=0)
    settings = col(JSONB, nullable=False)
    __table_args__ = (
        Index("embedding_due", "status", "due"),
        Index(
            "embedding_pending",
            "version",
            unique=True,
            postgresql_where=text("status in ('Queued','Processing')"),
        ),
    )


class Memory(Base):
    __tablename__ = "memory_entries"
    owner = fk()
    document = child("documents")
    version = child("document_versions")
    content = child("extracted_contents")
    chunk = child("document_chunks")
    position = col(Integer, nullable=False)
    segment = col(Integer, nullable=False)
    start = col(Integer, nullable=False)
    end = col(Integer, nullable=False)
    body = field()
    digest = field()
    kind = field("Knowledge Segment")
    status = field("Active")
    actor = fk()
    provenance = col(JSONB, nullable=False)
    activated = col(DateTime(timezone=True), default=now)
    retrieved = instant()
    hits = col(Integer, default=0, nullable=False)
    __table_args__ = (
        UniqueConstraint("chunk", "segment"),
        Index("memory_scope", "owner", "status", "digest"),
        CheckConstraint('"end">start AND segment>=0'),
        Index(
            "memory_words", text("to_tsvector('simple',body)"), postgresql_using="gin"
        ),
    )


class Generation(Base):
    __tablename__ = "memory_versions"
    memory = child("memory_entries")
    job = child("embedding_jobs")
    model = fk("embedding_models")
    number = col(Integer, nullable=False)
    active = col(Boolean, default=True, nullable=False)
    vector = deferred(col(Vector(384), nullable=False))
    __table_args__ = (
        UniqueConstraint("memory", "number"),
        Index(
            "published_vector", "memory", unique=True, postgresql_where=text("active")
        ),
    )


class Event(Base):
    __tablename__ = "memory_events"
    owner = fk()
    actor = fk(optional=True)
    document = child("documents")
    memory = col(ForeignKey("memory_entries.id", ondelete="CASCADE"), index=True)
    job = col(ForeignKey("embedding_jobs.id", ondelete="CASCADE"), index=True)
    action = field()


class Retrieval(Base):
    __tablename__ = "retrieval_logs"
    owner = fk()
    mode = field()
    duration_ms = col(Integer, nullable=False)
    params = col(JSONB, nullable=False)
    count = col(Integer, nullable=False)
    hidden = col(Boolean, default=False, nullable=False)


class Result(Base):
    __tablename__ = "retrieval_results"
    request = child("retrieval_logs")
    generation = child("memory_versions")
    rank = col(Integer, nullable=False)
    scores = col(JSONB, nullable=False)
    __table_args__ = (UniqueConstraint("request", "rank"),)


class Relationship(Base):
    """One current human decision per unordered pair of immutable passages."""

    __tablename__ = "memory_relationships"
    first_id = child("memory_entries")
    second_id = child("memory_entries")
    actor = fk()
    decision = field()
    evidence = col(JSONB, nullable=False)
    __table_args__ = (
        UniqueConstraint("first_id", "second_id"),
        CheckConstraint("first_id < second_id"),
        CheckConstraint("decision in ('Confirmed','Dismissed')"),
    )
