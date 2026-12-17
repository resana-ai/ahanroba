"""The mark of an outbox row that was set aside (docs/runbooks/outbox-publish.md)."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("outbox", sa.Column("refused", sa.String(20), nullable=True))
    op.create_index(
        "ix_outbox_refused",
        "outbox",
        ["refused"],
        postgresql_where=sa.text("refused IS NOT NULL"),
    )


def downgrade() -> None:
    # the version before puts everything it does not know on the bus; events that came from there
    # are closed and kept
    op.execute(
        "UPDATE outbox SET published_at = now() WHERE topic = 'incoming' AND published_at IS NULL"
    )
    op.drop_index("ix_outbox_refused", table_name="outbox")
    op.drop_column("outbox", "refused")
