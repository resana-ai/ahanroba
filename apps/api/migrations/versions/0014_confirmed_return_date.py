"""A recruiter's confirmed return day is separate from a contact snooze."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("replies", sa.Column("confirmed_return_date", sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column("replies", "confirmed_return_date")
