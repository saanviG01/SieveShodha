from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Table,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB

from .db import Base, col, field, fk


def date():
    return col(DateTime(timezone=True), index=True)


def code():
    return col(String, unique=True, nullable=False)


class Settings(Base):
    __tablename__ = "firewall_settings"
    singleton = col(Boolean, unique=True, nullable=False, default=True)
    revision = col(Integer, nullable=False, default=1)
    mode = field("Monitor")
    hours = col(Integer, nullable=False, default=24)
    retention = col(Integer, nullable=False, default=90)
    requests = col(Boolean, nullable=False, default=True)
    notifications = col(Boolean, nullable=False, default=True)
    __table_args__ = (CheckConstraint("singleton AND mode IN ('Monitor','Enforce')"),)


class Purpose(Base):
    __tablename__ = "firewall_purposes"
    code = code()
    name = field()
    description = field()
    enabled = col(Boolean, default=True, nullable=False)
    justification = col(Boolean, default=False, nullable=False)
    approval = col(Boolean, default=False, nullable=False)
    hours = col(Integer, default=12, nullable=False)


class Assignment(Base):
    __tablename__ = "firewall_purpose_assignments"
    purpose = fk("firewall_purposes")
    actor = fk()
    subject = fk(optional=True)
    role = field()
    reason = field()
    starts = date()
    expires = date()
    revoked = date()
    __table_args__ = (
        CheckConstraint(
            "(subject is null and role in ('Admin','User')) or (subject is not null and role='')"
        ),
    )


resources = Table(
    "firewall_resources",
    Base.metadata,
    Column("id", Uuid(as_uuid=False), primary_key=True),
    Column(
        "live",
        Uuid(as_uuid=False),
        ForeignKey("document_versions.id", ondelete="SET NULL"),
        unique=True,
    ),
    CheckConstraint("live is null or id = live"),
)


class Label(Base):
    __tablename__ = "resource_classifications"
    version = fk("firewall_resources")
    actor = fk()
    level = field()
    reason = field()
    __table_args__ = (
        CheckConstraint(
            "level in ('Public','Internal','Confidential','Restricted','Unclassified')"
        ),
    )


class Policy(Base):
    __tablename__ = "firewall_policies"
    code = code()
    status = field("Draft")
    active = col(Integer)
    actor = fk()


class Revision(Base):
    __tablename__ = "firewall_policy_versions"
    policy = fk("firewall_policies")
    number = col(Integer, nullable=False)
    definition = col(JSONB, nullable=False)
    reason = field()
    actor = fk()
    __table_args__ = (UniqueConstraint("policy", "number"),)


class Access(Base):
    __tablename__ = "firewall_access_requests"
    subject = fk()
    version = fk("firewall_resources")
    purpose = fk("firewall_purposes")
    rule = fk("firewall_policy_versions")
    operation = field()
    reason = field()
    hours = col(Integer, nullable=False)
    status = field("Pending")
    reviewer = fk(optional=True)
    comment = field()
    expires = date()
    __table_args__ = (
        CheckConstraint("hours > 0 and (reviewer is null or reviewer <> subject)"),
    )


class Grant(Base):
    __tablename__ = "firewall_access_grants"
    request = fk("firewall_access_requests")
    actor = fk()
    expires = col(DateTime(timezone=True), nullable=False, index=True)
    revoked = date()
    revoker = fk(optional=True)
    warned = col(DateTime(timezone=True))
    ended = col(DateTime(timezone=True))
    revocation_reason = col(String)
    reason = field()
    __table_args__ = (
        UniqueConstraint("request"),
        CheckConstraint("expires > created"),
    )


class Emergency(Base):
    __tablename__ = "firewall_emergency_events"
    scope = field()
    target = field()
    actor = fk()
    reason = field()
    expires = date()
    released = date()
    releaser = fk(optional=True)


class Decision(Base):
    __tablename__ = "firewall_decisions"
    correlation = col(Uuid(as_uuid=False), index=True, nullable=False)
    subject = fk()
    purpose = fk("firewall_purposes", True)
    version = col(Uuid(as_uuid=False), index=True)
    scan = col(Uuid(as_uuid=False))
    operation = field()
    level = field()
    mode = field()
    revision = col(Integer, nullable=False)
    evaluated = field()
    enforced = field()
    reasons = col(JSONB, nullable=False)
    trace = col(JSONB)
    duration_us = col(Integer, nullable=False)


class Match(Base):
    __tablename__ = "firewall_decision_policies"
    decision = col(
        ForeignKey("firewall_decisions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    rule = fk("firewall_policy_versions")
    effect = field()
