from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("talent_records", sa.Column("kadr_status", sa.String(20), nullable=True))
    op.add_column("talent_records", sa.Column("kadr_job_title", sa.String(200), nullable=True))
    op.add_column(
        "talent_records", sa.Column("kadr_status_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "talent_records", sa.Column("kadr_checked_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_index(
        "ix_talent_records_kadr",
        "talent_records",
        ["tenant_id", "kadr_checked_at"],
        postgresql_where=sa.text("kadr_candidate_ref IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_talent_records_kadr", table_name="talent_records")
    for column in ("kadr_checked_at", "kadr_status_at", "kadr_job_title", "kadr_status"):
        op.drop_column("talent_records", column)
