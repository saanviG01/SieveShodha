"""Scanner history is owned by the version. Reviews never mutate evidence."""

from sqlalchemy import ForeignKey, Index, Integer, String, UniqueConstraint, Uuid, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import mapped_column as col

from .db import Base, child, field, fk
from .memory_db import instant


class Settings(Base):
    __tablename__ = "scanner_settings"
    author = fk()
    data = col(JSONB, nullable=False)


class Rule(Base):
    __tablename__ = "security_rules"
    code = col(String, index=True, nullable=False)
    revision = col(Integer, nullable=False)
    author = fk()
    data = col(JSONB, nullable=False)
    __table_args__ = (UniqueConstraint("code", "revision"),)


class Worker(Base):
    __tablename__ = "scanner_workers"
    heartbeat = instant()


class Scan(Base):
    __tablename__ = "scan_jobs"
    document = child("documents")
    version = child("document_versions")
    memory = col(ForeignKey("memory_entries.id", ondelete="CASCADE"), index=True)
    requester = fk(optional=True)
    batch = col(Uuid(as_uuid=False), index=True)
    profile = field()
    trigger = field()
    target = field()
    signature = field()
    revision = field()
    config = col(JSONB, nullable=False)
    status = field("Queued")
    stage = field("Waiting")
    error = field()
    progress = col(Integer, default=0, nullable=False)
    attempts = col(Integer, default=0, nullable=False)
    worker = fk("scanner_workers", True)
    lease = col(Uuid(as_uuid=False))
    heartbeat = instant()
    expires = instant()
    started = instant()
    finished = instant()
    __table_args__ = (
        Index("scan_queue", "status", "created"),
        Index("scan_lookup", "target", "created"),
        Index(
            "scan_active",
            "target",
            unique=True,
            postgresql_where=text("status IN ('Queued','Running')"),
        ),
    )


class Result(Base):
    __tablename__ = "scan_results"
    job = child("scan_jobs")
    snapshot = col(JSONB, nullable=False)
    coverage = field()
    verdict = field()
    score = col(Integer)
    level = field()
    breakdown = col(JSONB, nullable=False)
    duration_ms = col(Integer)
    __table_args__ = (UniqueConstraint("job"),)


class Run(Base):
    __tablename__ = "scan_detector_runs"
    result = child("scan_results")
    code = field()
    status = field()
    inspected = col(Integer)
    total = col(Integer)
    count = col(Integer)
    duration_ms = col(Integer)
    limitation = field()
    __table_args__ = (UniqueConstraint("result", "code"),)


class Finding(Base):
    __tablename__ = "security_findings"
    result = child("scan_results")
    code = col(String, index=True, nullable=False)
    title = field()
    severity = col(String, index=True, nullable=False)
    confidence = field()
    evidence = field()
    location = col(JSONB, nullable=False)
    related = col(ForeignKey("document_versions.id", ondelete="SET NULL"), index=True)
    fingerprint = field()
    status = col(String, index=True, default="Open", nullable=False)
    __table_args__ = (UniqueConstraint("result", "fingerprint"),)


class Review(Base):
    __tablename__ = "finding_reviews"
    finding = child("security_findings")
    reviewer = fk()
    previous = field()
    decision = field()
    reason = field()
    fingerprint = field()
