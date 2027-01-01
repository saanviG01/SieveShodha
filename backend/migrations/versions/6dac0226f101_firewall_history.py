"""Keep stable version identities when a document is removed."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "6dac0226f101"
down_revision = "6dac0226f100"
tables = ("resource_classifications", "firewall_access_requests")


def upgrade():
    op.create_table(
        "firewall_resources",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "live",
            sa.Uuid(),
            sa.ForeignKey("document_versions.id", ondelete="SET NULL"),
            unique=True,
        ),
        sa.CheckConstraint("live is null or id = live"),
    )
    op.execute("""INSERT INTO firewall_resources(id,live)
        SELECT version,version FROM resource_classifications UNION
        SELECT version,version FROM firewall_access_requests""")
    for name in tables:
        op.drop_constraint(name + "_version_fkey", name, type_="foreignkey")
        op.create_foreign_key(
            name + "_version_fkey", name, "firewall_resources", ["version"], ["id"]
        )
    op.add_column("firewall_decisions", sa.Column("trace", JSONB(), nullable=True))
    op.add_column(
        "firewall_access_grants", sa.Column("warned", sa.DateTime(timezone=True))
    )
    op.add_column(
        "firewall_access_grants", sa.Column("ended", sa.DateTime(timezone=True))
    )
    op.add_column(
        "firewall_access_grants",
        sa.Column("revocation_reason", sa.String(), nullable=True),
    )


def downgrade():
    for name in tables:
        op.drop_constraint(name + "_version_fkey", name, type_="foreignkey")
        op.create_foreign_key(
            name + "_version_fkey", name, "document_versions", ["version"], ["id"]
        )
    op.drop_table("firewall_resources")
    op.drop_column("firewall_decisions", "trace")
    for key in ("warned", "ended", "revocation_reason"):
        op.drop_column("firewall_access_grants", key)
