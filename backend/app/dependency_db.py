"""Only job inputs and state are durable. Never persist authorized subgraphs."""

from sqlalchemy import Column, DateTime, Index, Integer, Uuid
from sqlalchemy.dialects.postgresql import JSONB

from app.chat_db import Evidence
from app.db import Base, field, fk

Index("ix_dep_generation", Evidence.manifest["generation"].astext)


class Analysis(Base):
    __tablename__ = "dependency_analysis_jobs"
    owner = fk()
    session = Column(Uuid(as_uuid=False), nullable=False)
    purpose = fk("firewall_purposes", True)
    config = Column(JSONB, nullable=False)
    revision = Column(Integer, nullable=False)
    status = field("Queued")
    attempts = Column(Integer, nullable=False, default=0)
    token = Column(Uuid(as_uuid=False))
    expires = Column(DateTime(timezone=True))
    __table_args__ = (
        Index("ix_dep_queue", "status", "expires"),
        Index("ix_dep_owner", "owner", "created"),
    )
