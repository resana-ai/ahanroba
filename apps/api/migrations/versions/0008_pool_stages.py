from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "pool_memberships",
        sa.Column("stage", sa.String(20), nullable=False, server_default="new"),
    )
    op.add_column(
        "pool_memberships",
        sa.Column("stage_changed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column("pool_memberships", sa.Column("stage_changed_by", sa.String(64), nullable=True))
    op.add_column("pool_memberships", sa.Column("stage_reason", sa.String(40), nullable=True))
    op.create_index("ix_pool_memberships_pool_stage", "pool_memberships", ["pool_id", "stage"])


def downgrade() -> None:
    op.drop_index("ix_pool_memberships_pool_stage", table_name="pool_memberships")
    op.drop_column("pool_memberships", "stage_reason")
    op.drop_column("pool_memberships", "stage_changed_by")
    op.drop_column("pool_memberships", "stage_changed_at")
    op.drop_column("pool_memberships", "stage")
