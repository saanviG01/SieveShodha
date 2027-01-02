"""Bounded jobs and reverse attribution lookup."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "7dac0226f102"
down_revision = "6dac0226f101"


def upgrade():
    op.create_table(
        "dependency_analysis_jobs",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("owner", sa.Uuid, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("session", sa.Uuid, nullable=False),
        sa.Column("purpose", sa.Uuid, sa.ForeignKey("firewall_purposes.id")),
        sa.Column("config", JSONB, nullable=False),
        sa.Column("revision", sa.Integer, nullable=False),
        sa.Column("status", sa.String, nullable=False),
        sa.Column("attempts", sa.Integer, nullable=False),
        sa.Column("token", sa.Uuid),
        *[
            sa.Column(k, sa.DateTime(timezone=True), nullable=k == "expires")
            for k in ("created", "updated", "expires")
        ],
    )
    for name, cols in [
        ("ix_dependency_analysis_jobs_owner", ["owner"]),
        ("ix_dependency_analysis_jobs_purpose", ["purpose"]),
        ("ix_dep_queue", ["status", "expires"]),
        ("ix_dep_owner", ["owner", "created"]),
        ("ix_dependency_analysis_jobs_created", ["created"]),
    ]:
        op.create_index(name, "dependency_analysis_jobs", cols)
    op.execute(
        "CREATE INDEX ix_dep_generation ON response_memory_links ((manifest ->> 'generation'))"
    )


def downgrade():
    op.drop_index("ix_dep_generation", table_name="response_memory_links")
    op.drop_table("dependency_analysis_jobs")
