from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

POLICY = (
    "current_setting('app.rls_bypass', true) = 'on' "
    "OR tenant_id = current_setting('app.tenant_id', true)"
)


def upgrade() -> None:
    op.create_table(
        "pool_stage_changes",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("pool_id", sa.String(40), nullable=False),
        sa.Column("talent_ref", sa.String(80), nullable=False),
        sa.Column("from_stage", sa.String(20), nullable=False),
        sa.Column("to_stage", sa.String(20), nullable=False),
        sa.Column("reason", sa.String(40), nullable=False),
        sa.Column("changed_by", sa.String(64), nullable=True),
        sa.Column(
            "at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("tenant_id", sa.String(64), nullable=False),
        sa.ForeignKeyConstraint(
            ["pool_id"],
            ["pools.id"],
            name=op.f("fk_pool_stage_changes_pool_id_pools"),
            ondelete="CASCADE",
            deferrable=True,
            initially="DEFERRED",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pool_stage_changes")),
    )
    op.create_index(
        op.f("ix_pool_stage_changes_tenant_id"), "pool_stage_changes", ["tenant_id"], unique=False
    )
    op.create_index(
        op.f("ix_pool_stage_changes_talent_ref"), "pool_stage_changes", ["talent_ref"], unique=False
    )
    op.create_index("ix_pool_stage_changes_pool_at", "pool_stage_changes", ["pool_id", "at"])
    op.execute("ALTER TABLE pool_stage_changes ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pool_stage_changes FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY tenant_isolation ON pool_stage_changes USING ({POLICY}) WITH CHECK ({POLICY})"
    )
    # Members already past "new" get one change each, so the funnel starts from today's stages.
    op.execute("SELECT set_config('app.rls_bypass', 'on', true)")
    op.execute(
        "INSERT INTO pool_stage_changes"
        " (tenant_id, pool_id, talent_ref, from_stage, to_stage, reason, changed_by, at)"
        " SELECT tenant_id, pool_id, talent_ref, 'new', stage, coalesce(stage_reason, 'manual'),"
        " stage_changed_by, coalesce(stage_changed_at, added_at)"
        " FROM pool_memberships WHERE stage <> 'new'"
    )


def downgrade() -> None:
    op.drop_table("pool_stage_changes")
