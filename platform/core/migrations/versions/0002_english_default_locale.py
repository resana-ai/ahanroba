from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "users",
        "locale",
        existing_type=sa.String(length=5),
        existing_nullable=False,
        server_default="en",
    )


def downgrade() -> None:
    op.alter_column(
        "users",
        "locale",
        existing_type=sa.String(length=5),
        existing_nullable=False,
        server_default="fa",
    )
