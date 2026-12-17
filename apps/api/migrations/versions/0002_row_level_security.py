from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TENANT_TABLES = (
    "talent_records",
    "talent_versions",
    "contact_points",
    "provenances",
    "contactability",
    "contact_preferences",
    "preference_tokens",
    "tags",
    "talent_tags",
    "notes",
    "timeline_events",
    "merge_suggestions",
    "merge_history",
    "import_batches",
    "import_files",
    "import_chunks",
    "pools",
    "pool_memberships",
    "saved_searches",
    "saved_views",
    "tasks",
    "off_limits",
    "network_contact_requests",
    "network_views",
    "sourcing_missions",
    "shortlist_items",
    "mission_templates",
    "notifications",
    "senders",
    "message_templates",
    "campaigns",
    "campaign_steps",
    "enrollments",
    "outbound_messages",
    "replies",
    "audit_log",
    "org_settings",
    "user_settings",
    "export_jobs",
    "dsr_tasks",
    "outreach_suspensions",
)
POLICY = (
    "current_setting('app.rls_bypass', true) = 'on' "
    "OR tenant_id = current_setting('app.tenant_id', true)"
)


def upgrade() -> None:
    for table in TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} USING ({POLICY}) WITH CHECK ({POLICY})"
        )


def downgrade() -> None:
    for table in TENANT_TABLES:
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
