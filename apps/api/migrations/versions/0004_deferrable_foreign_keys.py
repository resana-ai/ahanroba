from collections.abc import Sequence

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _alter(mode: str) -> None:
    op.execute(
        f"""
        DO $$
        DECLARE fk record;
        BEGIN
            FOR fk IN
                SELECT c.conname, t.relname
                FROM pg_constraint c
                JOIN pg_class t ON t.oid = c.conrelid
                JOIN pg_namespace n ON n.oid = t.relnamespace
                WHERE c.contype = 'f' AND n.nspname = 'public'
            LOOP
                EXECUTE format('ALTER TABLE %I ALTER CONSTRAINT %I {mode}', fk.relname, fk.conname);
            END LOOP;
        END
        $$;
        """
    )


def upgrade() -> None:
    _alter("DEFERRABLE INITIALLY DEFERRED")


def downgrade() -> None:
    _alter("NOT DEFERRABLE")
