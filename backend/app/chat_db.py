from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Index,
    Integer,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB

from app.db import Base, child, col, field, fk


class Configuration(Base):
    __tablename__ = "llm_configurations"
    actor = fk()
    data = col(JSONB, nullable=False)
    model_info = col(JSONB, nullable=False)


class Preferences(Base):
    __tablename__ = "chat_preferences"
    owner = fk()
    data = col(JSONB, nullable=False)
    __table_args__ = (UniqueConstraint("owner"),)


class Chat(Base):
    __tablename__ = "chat_sessions"
    owner = fk()
    purpose = fk("firewall_purposes", True)
    justification = field()
    purpose_until = col(DateTime(timezone=True))
    title = field("New conversation")
    scope = col(JSONB, nullable=False)
    mode = field("hybrid")
    pinned = col(Boolean, nullable=False, default=False)
    archived = col(Boolean, nullable=False, default=False)
    expires = col(DateTime(timezone=True), nullable=False, index=True)
    __table_args__ = (
        Index("chat_owner_recent", "owner", "updated"),
        CheckConstraint("mode in ('keyword','semantic','hybrid')"),
    )


class Response(Base):
    """Each attempt owns a question revision and its optional published answer."""

    __tablename__ = "chat_response_generations"
    chat = child("chat_sessions")
    request = col(Uuid(as_uuid=False), nullable=False)
    previous = col(Uuid(as_uuid=False))
    retrieval = col(Uuid(as_uuid=False), index=True)
    question = field()
    answer = field()
    status = field("Running")
    mode = field()
    template = field()
    config = col(JSONB, nullable=False)
    metrics = col(JSONB, default=dict, nullable=False)
    validation = col(JSONB, default=dict, nullable=False)
    events = col(JSONB, default=list, nullable=False)
    __table_args__ = (
        UniqueConstraint("chat", "request"),
        Index(
            "one_chat_generation",
            "chat",
            unique=True,
            postgresql_where=text("status = 'Running'"),
        ),
        Index("chat_status", "status", "created"),
    )


class Evidence(Base):
    """Historical identifiers must survive source deletion for fail-closed reads."""

    __tablename__ = "response_memory_links"
    response = child("chat_response_generations")
    memory = col(Uuid(as_uuid=False), nullable=False, index=True)
    version = col(Uuid(as_uuid=False), nullable=False, index=True)
    rank = col(Integer, nullable=False)
    manifest = col(JSONB, nullable=False)
    __table_args__ = (UniqueConstraint("response", "rank"), CheckConstraint("rank>0"))


class Feedback(Base):
    __tablename__ = "response_feedback"
    response = child("chat_response_generations")
    category = field()
    comment = field()
    expected = field()
    citation = field()
    status = field("Pending Review")
    __table_args__ = (
        UniqueConstraint("response"),
        Index("feedback_category", "category"),
    )
