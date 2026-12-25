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
)
from sqlalchemy.orm import DeclarativeBase, sessionmaker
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
        yield s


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
    __tablename__ = "document_reviews"
    document = col(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False
    )
    reviewer = fk()
    status = field()
    comments = field()


class Audit(Base):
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
