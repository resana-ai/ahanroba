from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "audit_log",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("actor_id", sa.String(length=64), nullable=True),
        sa.Column("action", sa.String(length=60), nullable=False),
        sa.Column("target", sa.String(length=80), nullable=True),
        sa.Column("meta", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_log")),
    )
    op.create_index(op.f("ix_audit_log_action"), "audit_log", ["action"], unique=False)
    op.create_index(op.f("ix_audit_log_actor_id"), "audit_log", ["actor_id"], unique=False)
    op.create_index(op.f("ix_audit_log_at"), "audit_log", ["at"], unique=False)
    op.create_index(op.f("ix_audit_log_tenant_id"), "audit_log", ["tenant_id"], unique=False)
    op.create_table(
        "campaigns",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("goal", sa.String(length=20), nullable=False),
        sa.Column("role_title", sa.String(length=200), nullable=True),
        sa.Column("audience_ref", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("sender_id", sa.String(length=40), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("pause_reason", sa.String(length=30), nullable=True),
        sa.Column("approval_ref", sa.String(length=64), nullable=True),
        sa.Column("core_sequence_id", sa.String(length=64), nullable=True),
        sa.Column("owner_id", sa.String(length=64), nullable=False),
        sa.Column("locale", sa.String(length=5), nullable=False),
        sa.Column("note_for_approver", sa.String(length=200), nullable=True),
        sa.Column("launch_summary", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "personalization_overrides", postgresql.JSONB(astext_type=sa.Text()), nullable=False
        ),
        sa.Column("launched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("mission_id", sa.String(length=40), nullable=True),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_campaigns")),
    )
    op.create_index(op.f("ix_campaigns_tenant_id"), "campaigns", ["tenant_id"], unique=False)
    op.create_index(
        "ix_campaigns_tenant_status", "campaigns", ["tenant_id", "status"], unique=False
    )
    op.create_table(
        "dsr_tasks",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("core_dsr_id", sa.String(length=64), nullable=True),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("source", sa.String(length=30), nullable=False),
        sa.Column("matched_talent_ids", postgresql.ARRAY(sa.String()), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dsr_tasks")),
    )
    op.create_index(op.f("ix_dsr_tasks_tenant_id"), "dsr_tasks", ["tenant_id"], unique=False)
    op.create_table(
        "export_jobs",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("requested_by", sa.String(length=64), nullable=False),
        sa.Column("filters", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("watermark", sa.String(length=300), nullable=False),
        sa.Column("file_key", sa.String(length=300), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_export_jobs")),
    )
    op.create_index(op.f("ix_export_jobs_tenant_id"), "export_jobs", ["tenant_id"], unique=False)
    op.create_table(
        "idempotency_keys",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("scope", sa.String(length=160), nullable=False),
        sa.Column("key", sa.String(length=200), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=True),
        sa.Column("response", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_idempotency_keys")),
        sa.UniqueConstraint("scope", "key", name=op.f("uq_idempotency_keys_scope_key")),
    )
    op.create_index(
        op.f("ix_idempotency_keys_created_at"), "idempotency_keys", ["created_at"], unique=False
    )
    op.create_table(
        "import_batches",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("source_type", sa.String(length=30), nullable=False),
        sa.Column("declared_basis", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("attestation", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("mapping", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("mapping_proposal", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("preview_rows", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "dropped_columns", postgresql.ARRAY(sa.String()), server_default="{}", nullable=False
        ),
        sa.Column(
            "stats", postgresql.JSONB(astext_type=sa.Text()), server_default="{}", nullable=False
        ),
        sa.Column(
            "progress", postgresql.JSONB(astext_type=sa.Text()), server_default="{}", nullable=False
        ),
        sa.Column("errors_file_key", sa.String(length=300), nullable=True),
        sa.Column(
            "error_summary",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
        sa.Column("committed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reverted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_import_batches")),
    )
    op.create_index(op.f("ix_import_batches_status"), "import_batches", ["status"], unique=False)
    op.create_index(
        op.f("ix_import_batches_tenant_id"), "import_batches", ["tenant_id"], unique=False
    )
    op.create_table(
        "merge_history",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("survivor_id", sa.String(length=40), nullable=False),
        sa.Column("merged_id", sa.String(length=40), nullable=False),
        sa.Column("survivor_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("merged_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("moved", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("merged_by", sa.String(length=64), nullable=True),
        sa.Column(
            "merged_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("unmerged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_merge_history")),
    )
    op.create_index(
        op.f("ix_merge_history_merged_id"), "merge_history", ["merged_id"], unique=False
    )
    op.create_index(
        op.f("ix_merge_history_survivor_id"), "merge_history", ["survivor_id"], unique=False
    )
    op.create_index(
        op.f("ix_merge_history_tenant_id"), "merge_history", ["tenant_id"], unique=False
    )
    op.create_table(
        "merge_suggestions",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("a", sa.String(length=40), nullable=False),
        sa.Column("b", sa.String(length=40), nullable=False),
        sa.Column("signals", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("decided_by", sa.String(length=64), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_merge_suggestions")),
        sa.UniqueConstraint("tenant_id", "a", "b", name=op.f("uq_merge_suggestions_tenant_id_a_b")),
    )
    op.create_index(op.f("ix_merge_suggestions_a"), "merge_suggestions", ["a"], unique=False)
    op.create_index(op.f("ix_merge_suggestions_b"), "merge_suggestions", ["b"], unique=False)
    op.create_index(
        op.f("ix_merge_suggestions_tenant_id"), "merge_suggestions", ["tenant_id"], unique=False
    )
    op.create_table(
        "message_templates",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("kind", sa.String(length=30), nullable=False),
        sa.Column("channel", sa.String(length=20), nullable=False),
        sa.Column("locale", sa.String(length=5), nullable=False),
        sa.Column("subject", sa.String(length=300), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("variables", postgresql.ARRAY(sa.String()), nullable=False),
        sa.Column("required_blocks", postgresql.ARRAY(sa.String()), nullable=False),
        sa.Column("lint_status", sa.String(length=20), nullable=False),
        sa.Column("lint_report", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_by", sa.String(length=64), nullable=True),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_message_templates")),
    )
    op.create_index(
        op.f("ix_message_templates_tenant_id"), "message_templates", ["tenant_id"], unique=False
    )
    op.create_table(
        "mission_templates",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("brief", sa.Text(), nullable=False),
        sa.Column("must_have", postgresql.ARRAY(sa.String()), nullable=False),
        sa.Column("nice_to_have", postgresql.ARRAY(sa.String()), nullable=False),
        sa.Column("target_count", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_mission_templates")),
    )
    op.create_index(
        op.f("ix_mission_templates_tenant_id"), "mission_templates", ["tenant_id"], unique=False
    )
    op.create_table(
        "network_contact_requests",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("resana_profile_id", sa.String(length=64), nullable=False),
        sa.Column("requested_by", sa.String(length=64), nullable=False),
        sa.Column("message", sa.String(length=500), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("conversation_ref", sa.String(length=64), nullable=True),
        sa.Column("core_message_id", sa.String(length=64), nullable=True),
        sa.Column("talent_id", sa.String(length=40), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_network_contact_requests")),
    )
    op.create_index(
        op.f("ix_network_contact_requests_resana_profile_id"),
        "network_contact_requests",
        ["resana_profile_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_network_contact_requests_tenant_id"),
        "network_contact_requests",
        ["tenant_id"],
        unique=False,
    )
    op.create_index(
        "uq_ncr_pending",
        "network_contact_requests",
        ["tenant_id", "resana_profile_id"],
        unique=True,
        postgresql_where="status = 'pending'",
    )
    op.create_table(
        "network_views",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("resana_profile_id", sa.String(length=64), nullable=False),
        sa.Column("charged", sa.Boolean(), nullable=False),
        sa.Column(
            "viewed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_network_views")),
    )
    op.create_index(
        op.f("ix_network_views_tenant_id"), "network_views", ["tenant_id"], unique=False
    )
    op.create_index(
        "ix_network_views_user_at",
        "network_views",
        ["tenant_id", "user_id", "viewed_at"],
        unique=False,
    )
    op.create_table(
        "notifications",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=40), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("body", sa.String(length=1000), nullable=True),
        sa.Column("link", sa.String(length=300), nullable=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notifications")),
    )
    op.create_index(
        op.f("ix_notifications_tenant_id"), "notifications", ["tenant_id"], unique=False
    )
    op.create_index(
        "ix_notifications_user", "notifications", ["tenant_id", "user_id", "read_at"], unique=False
    )
    op.create_table(
        "off_limits",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("company_name", sa.String(length=200), nullable=False),
        sa.Column("company_key", sa.String(length=200), nullable=False),
        sa.Column("company_ref", sa.String(length=64), nullable=True),
        sa.Column("reason", sa.String(length=300), nullable=True),
        sa.Column("until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_off_limits")),
    )
    op.create_index(op.f("ix_off_limits_company_key"), "off_limits", ["company_key"], unique=False)
    op.create_index(op.f("ix_off_limits_tenant_id"), "off_limits", ["tenant_id"], unique=False)
    op.create_table(
        "org_settings",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("settings", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_org_settings")),
    )
    op.create_index(op.f("ix_org_settings_tenant_id"), "org_settings", ["tenant_id"], unique=False)
    op.create_table(
        "outbound_messages",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("campaign_id", sa.String(length=40), nullable=True),
        sa.Column("enrollment_id", sa.String(length=40), nullable=True),
        sa.Column("talent_id", sa.String(length=40), nullable=True),
        sa.Column("sender_id", sa.String(length=40), nullable=True),
        sa.Column("step", sa.Integer(), nullable=True),
        sa.Column("channel", sa.String(length=20), nullable=False),
        sa.Column("kind", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("sent_by", sa.String(length=64), nullable=True),
        sa.Column(
            "at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_outbound_messages")),
    )
    op.create_index(
        op.f("ix_outbound_messages_campaign_id"), "outbound_messages", ["campaign_id"], unique=False
    )
    op.create_index(
        op.f("ix_outbound_messages_enrollment_id"),
        "outbound_messages",
        ["enrollment_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_outbound_messages_talent_id"), "outbound_messages", ["talent_id"], unique=False
    )
    op.create_index(
        op.f("ix_outbound_messages_tenant_id"), "outbound_messages", ["tenant_id"], unique=False
    )
    op.create_table(
        "outbox",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=True),
        sa.Column("topic", sa.String(length=80), nullable=False),
        sa.Column("key", sa.String(length=80), nullable=False),
        sa.Column("type", sa.String(length=80), nullable=False),
        sa.Column("payload", sa.LargeBinary(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_outbox")),
    )
    op.create_table(
        "outreach_suspensions",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("lifted_by", sa.String(length=64), nullable=True),
        sa.Column("lift_requested_by", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("lifted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_outreach_suspensions")),
    )
    op.create_index(
        op.f("ix_outreach_suspensions_tenant_id"),
        "outreach_suspensions",
        ["tenant_id"],
        unique=False,
    )
    op.create_table(
        "pools",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.String(length=1000), nullable=True),
        sa.Column("owner_id", sa.String(length=64), nullable=False),
        sa.Column("visibility", sa.String(length=20), nullable=False),
        sa.Column("shared_with_hiring_managers", sa.Boolean(), nullable=False),
        sa.Column("mission_id", sa.String(length=40), nullable=True),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pools")),
    )
    op.create_index(op.f("ix_pools_tenant_id"), "pools", ["tenant_id"], unique=False)
    op.create_table(
        "processed_events",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("consumer", sa.String(length=80), nullable=False),
        sa.Column("event_id", sa.String(length=80), nullable=False),
        sa.Column(
            "processed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_processed_events")),
        sa.UniqueConstraint(
            "consumer", "event_id", name=op.f("uq_processed_events_consumer_event_id")
        ),
    )
    op.create_table(
        "saved_searches",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("owner_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("query_text", sa.String(length=500), nullable=False),
        sa.Column("filters", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("scope", sa.String(length=20), nullable=False),
        sa.Column("alert", sa.String(length=20), nullable=False),
        sa.Column("last_alert_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_alert_count", sa.Integer(), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_saved_searches")),
    )
    op.create_index(
        op.f("ix_saved_searches_owner_id"), "saved_searches", ["owner_id"], unique=False
    )
    op.create_index(
        op.f("ix_saved_searches_tenant_id"), "saved_searches", ["tenant_id"], unique=False
    )
    op.create_table(
        "saved_views",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("owner_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("page", sa.String(length=40), nullable=False),
        sa.Column("filters", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("columns", postgresql.ARRAY(sa.String()), nullable=False),
        sa.Column("shared", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_saved_views")),
    )
    op.create_index(op.f("ix_saved_views_tenant_id"), "saved_views", ["tenant_id"], unique=False)
    op.create_table(
        "senders",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("type", sa.String(length=20), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("address", sa.String(length=200), nullable=True),
        sa.Column("connection_id", sa.String(length=64), nullable=True),
        sa.Column("owner_id", sa.String(length=64), nullable=True),
        sa.Column("org_level", sa.Boolean(), nullable=False),
        sa.Column("daily_cap", sa.Integer(), nullable=False),
        sa.Column("warmup_stage", sa.Integer(), nullable=False),
        sa.Column("health", sa.String(length=20), nullable=False),
        sa.Column("unsub_rate_7d", sa.Float(), nullable=False),
        sa.Column("complaint_rate_7d", sa.Float(), nullable=False),
        sa.Column("bounce_rate_7d", sa.Float(), nullable=False),
        sa.Column("sent_7d", sa.Integer(), nullable=False),
        sa.Column("health_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_senders")),
    )
    op.create_index(op.f("ix_senders_tenant_id"), "senders", ["tenant_id"], unique=False)
    op.create_table(
        "sourcing_missions",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("brief", sa.Text(), nullable=False),
        sa.Column("must_have", postgresql.ARRAY(sa.String()), nullable=False),
        sa.Column("nice_to_have", postgresql.ARRAY(sa.String()), nullable=False),
        sa.Column("sources", postgresql.ARRAY(sa.String()), nullable=False),
        sa.Column("off_limits", postgresql.ARRAY(sa.String()), nullable=False),
        sa.Column("target_count", sa.Integer(), nullable=False),
        sa.Column("budget", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("agent_run_ref", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("status_reason", sa.String(length=300), nullable=True),
        sa.Column("progress", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("brief_preview", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("pool_id", sa.String(length=40), nullable=True),
        sa.Column("approval_request_id", sa.String(length=64), nullable=True),
        sa.Column("ai_cost", sa.Integer(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sourcing_missions")),
    )
    op.create_index(
        op.f("ix_sourcing_missions_status"), "sourcing_missions", ["status"], unique=False
    )
    op.create_index(
        op.f("ix_sourcing_missions_tenant_id"), "sourcing_missions", ["tenant_id"], unique=False
    )
    op.create_table(
        "tags",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("color", sa.String(length=20), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tags")),
        sa.UniqueConstraint("tenant_id", "name", name=op.f("uq_tags_tenant_id_name")),
    )
    op.create_index(op.f("ix_tags_tenant_id"), "tags", ["tenant_id"], unique=False)
    op.create_table(
        "talent_records",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("name_fa", sa.String(length=200), nullable=True),
        sa.Column("name_en", sa.String(length=200), nullable=True),
        sa.Column("name_key", sa.String(length=200), nullable=True),
        sa.Column("headline", sa.String(length=300), nullable=True),
        sa.Column("location", sa.String(length=100), nullable=True),
        sa.Column("remote_ok", sa.Boolean(), nullable=True),
        sa.Column("experience_years", sa.Integer(), nullable=True),
        sa.Column("skills", postgresql.ARRAY(sa.String()), server_default="{}", nullable=False),
        sa.Column("industries", postgresql.ARRAY(sa.String()), server_default="{}", nullable=False),
        sa.Column("companies", postgresql.ARRAY(sa.String()), server_default="{}", nullable=False),
        sa.Column(
            "experiences",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
        sa.Column(
            "education",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
        sa.Column(
            "links", postgresql.JSONB(astext_type=sa.Text()), server_default="[]", nullable=False
        ),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("resume_text", sa.Text(), nullable=True),
        sa.Column("resume_file_key", sa.String(length=300), nullable=True),
        sa.Column("resume_date", sa.Date(), nullable=True),
        sa.Column("resume_version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("extraction_ref", sa.String(length=64), nullable=True),
        sa.Column("resana_profile_ref", sa.String(length=64), nullable=True),
        sa.Column("kadr_candidate_ref", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
        sa.Column("primary_source", sa.String(length=30), nullable=False),
        sa.Column("primary_basis", sa.String(length=30), nullable=False),
        sa.Column("last_interaction_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("retention_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("snooze_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("merged_into", sa.String(length=40), nullable=True),
        sa.Column("owner_id", sa.String(length=64), nullable=True),
        sa.Column("created_by_batch", sa.String(length=40), nullable=True),
        sa.Column("last_campaign_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "field_provenance",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
        sa.Column(
            "field_confidence",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_talent_records")),
    )
    op.create_index(
        op.f("ix_talent_records_created_by_batch"),
        "talent_records",
        ["created_by_batch"],
        unique=False,
    )
    op.create_index(
        op.f("ix_talent_records_resana_profile_ref"),
        "talent_records",
        ["resana_profile_ref"],
        unique=False,
    )
    op.create_index(
        op.f("ix_talent_records_tenant_id"), "talent_records", ["tenant_id"], unique=False
    )
    op.create_index(
        "ix_talent_records_tenant_name_key",
        "talent_records",
        ["tenant_id", "name_key"],
        unique=False,
    )
    op.create_index(
        "ix_talent_records_tenant_status", "talent_records", ["tenant_id", "status"], unique=False
    )
    op.create_table(
        "user_settings",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("settings", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_settings")),
        sa.UniqueConstraint(
            "tenant_id", "user_id", name=op.f("uq_user_settings_tenant_id_user_id")
        ),
    )
    op.create_index(
        op.f("ix_user_settings_tenant_id"), "user_settings", ["tenant_id"], unique=False
    )
    op.create_table(
        "campaign_steps",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("campaign_id", sa.String(length=40), nullable=False),
        sa.Column("order", sa.Integer(), nullable=False),
        sa.Column("channel", sa.String(length=20), nullable=False),
        sa.Column("delay_days", sa.Integer(), nullable=False),
        sa.Column("template_id", sa.String(length=40), nullable=True),
        sa.Column("subject", sa.String(length=300), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("personalization", sa.Boolean(), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(
            ["campaign_id"],
            ["campaigns.id"],
            name=op.f("fk_campaign_steps_campaign_id_campaigns"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_campaign_steps")),
        sa.UniqueConstraint(
            "campaign_id", "order", name=op.f("uq_campaign_steps_campaign_id_order")
        ),
    )
    op.create_index(
        op.f("ix_campaign_steps_campaign_id"), "campaign_steps", ["campaign_id"], unique=False
    )
    op.create_index(
        op.f("ix_campaign_steps_tenant_id"), "campaign_steps", ["tenant_id"], unique=False
    )
    op.create_table(
        "contact_points",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("talent_id", sa.String(length=40), nullable=False),
        sa.Column("type", sa.String(length=20), nullable=False),
        sa.Column("value_encrypted", sa.Text(), nullable=False),
        sa.Column("value_hash", sa.String(length=64), nullable=False),
        sa.Column("masked", sa.String(length=64), nullable=False),
        sa.Column("verified", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("bounced", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("provenance_id", sa.String(length=40), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(
            ["talent_id"],
            ["talent_records.id"],
            name=op.f("fk_contact_points_talent_id_talent_records"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_contact_points")),
        sa.UniqueConstraint(
            "tenant_id",
            "type",
            "value_hash",
            name=op.f("uq_contact_points_tenant_id_type_value_hash"),
        ),
    )
    op.create_index(
        op.f("ix_contact_points_talent_id"), "contact_points", ["talent_id"], unique=False
    )
    op.create_index(
        op.f("ix_contact_points_tenant_id"), "contact_points", ["tenant_id"], unique=False
    )
    op.create_index(
        op.f("ix_contact_points_value_hash"), "contact_points", ["value_hash"], unique=False
    )
    op.create_table(
        "contact_preferences",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("talent_id", sa.String(length=40), nullable=False),
        sa.Column("channel", sa.String(length=20), nullable=True),
        sa.Column("state", sa.String(length=20), nullable=False),
        sa.Column("until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source", sa.String(length=30), nullable=False),
        sa.Column(
            "at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(
            ["talent_id"],
            ["talent_records.id"],
            name=op.f("fk_contact_preferences_talent_id_talent_records"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_contact_preferences")),
    )
    op.create_index(
        op.f("ix_contact_preferences_talent_id"), "contact_preferences", ["talent_id"], unique=False
    )
    op.create_index(
        op.f("ix_contact_preferences_tenant_id"), "contact_preferences", ["tenant_id"], unique=False
    )
    op.create_table(
        "contactability",
        sa.Column("talent_id", sa.String(length=40), nullable=False),
        sa.Column("channel", sa.String(length=20), nullable=False),
        sa.Column("state", sa.String(length=30), nullable=False),
        sa.Column("reason", sa.String(length=60), nullable=False),
        sa.Column(
            "computed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(
            ["talent_id"],
            ["talent_records.id"],
            name=op.f("fk_contactability_talent_id_talent_records"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("talent_id", "channel", name=op.f("pk_contactability")),
    )
    op.create_index(
        op.f("ix_contactability_tenant_id"), "contactability", ["tenant_id"], unique=False
    )
    op.create_table(
        "enrollments",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("campaign_id", sa.String(length=40), nullable=False),
        sa.Column("talent_id", sa.String(length=40), nullable=False),
        sa.Column("state", sa.String(length=20), nullable=False),
        sa.Column("channel", sa.String(length=20), nullable=False),
        sa.Column("personal_line", sa.Text(), nullable=True),
        sa.Column("personalized_preview", sa.Text(), nullable=True),
        sa.Column("personal_line_source", sa.String(length=20), nullable=True),
        sa.Column("last_step", sa.Integer(), nullable=False),
        sa.Column("core_enrollment_id", sa.String(length=64), nullable=True),
        sa.Column("stopped_reason", sa.String(length=60), nullable=True),
        sa.Column("next_step_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "enrolled_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(
            ["campaign_id"],
            ["campaigns.id"],
            name=op.f("fk_enrollments_campaign_id_campaigns"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["talent_id"],
            ["talent_records.id"],
            name=op.f("fk_enrollments_talent_id_talent_records"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_enrollments")),
        sa.UniqueConstraint(
            "campaign_id", "talent_id", name=op.f("uq_enrollments_campaign_id_talent_id")
        ),
    )
    op.create_index(
        op.f("ix_enrollments_campaign_id"), "enrollments", ["campaign_id"], unique=False
    )
    op.create_index(op.f("ix_enrollments_talent_id"), "enrollments", ["talent_id"], unique=False)
    op.create_index(op.f("ix_enrollments_tenant_id"), "enrollments", ["tenant_id"], unique=False)
    op.create_index(
        "ix_enrollments_tenant_talent_at",
        "enrollments",
        ["tenant_id", "talent_id", "enrolled_at"],
        unique=False,
    )
    op.create_table(
        "import_chunks",
        sa.Column("batch_id", sa.String(length=40), nullable=False),
        sa.Column("chunk_no", sa.Integer(), nullable=False),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "committed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(
            ["batch_id"],
            ["import_batches.id"],
            name=op.f("fk_import_chunks_batch_id_import_batches"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("batch_id", "chunk_no", name=op.f("pk_import_chunks")),
    )
    op.create_index(
        op.f("ix_import_chunks_tenant_id"), "import_chunks", ["tenant_id"], unique=False
    )
    op.create_table(
        "import_files",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("batch_id", sa.String(length=40), nullable=False),
        sa.Column("filename", sa.String(length=300), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("size", sa.BigInteger(), nullable=False),
        sa.Column("content_type", sa.String(length=120), nullable=True),
        sa.Column("file_sha256", sa.String(length=64), nullable=False),
        sa.Column("s3_key", sa.String(length=300), nullable=False),
        sa.Column("upload_id", sa.String(length=300), nullable=True),
        sa.Column("part_count", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(
            ["batch_id"],
            ["import_batches.id"],
            name=op.f("fk_import_files_batch_id_import_batches"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_import_files")),
        sa.UniqueConstraint(
            "batch_id", "file_sha256", name=op.f("uq_import_files_batch_id_file_sha256")
        ),
    )
    op.create_index(op.f("ix_import_files_batch_id"), "import_files", ["batch_id"], unique=False)
    op.create_index(op.f("ix_import_files_tenant_id"), "import_files", ["tenant_id"], unique=False)
    op.create_table(
        "notes",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("talent_id", sa.String(length=40), nullable=False),
        sa.Column("author_id", sa.String(length=64), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("visibility", sa.String(length=20), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["talent_id"],
            ["talent_records.id"],
            name=op.f("fk_notes_talent_id_talent_records"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notes")),
    )
    op.create_index(op.f("ix_notes_talent_id"), "notes", ["talent_id"], unique=False)
    op.create_index(op.f("ix_notes_tenant_id"), "notes", ["tenant_id"], unique=False)
    op.create_table(
        "pool_memberships",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("pool_id", sa.String(length=40), nullable=False),
        sa.Column("talent_ref", sa.String(length=80), nullable=False),
        sa.Column("added_by", sa.String(length=64), nullable=True),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "added_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(
            ["pool_id"],
            ["pools.id"],
            name=op.f("fk_pool_memberships_pool_id_pools"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pool_memberships")),
        sa.UniqueConstraint(
            "pool_id", "talent_ref", name=op.f("uq_pool_memberships_pool_id_talent_ref")
        ),
    )
    op.create_index(
        op.f("ix_pool_memberships_pool_id"), "pool_memberships", ["pool_id"], unique=False
    )
    op.create_index(
        op.f("ix_pool_memberships_talent_ref"), "pool_memberships", ["talent_ref"], unique=False
    )
    op.create_index(
        op.f("ix_pool_memberships_tenant_id"), "pool_memberships", ["tenant_id"], unique=False
    )
    op.create_table(
        "preference_tokens",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("talent_id", sa.String(length=40), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("campaign_id", sa.String(length=40), nullable=True),
        sa.Column("enrollment_id", sa.String(length=40), nullable=True),
        sa.Column("channel", sa.String(length=20), nullable=True),
        sa.Column("purpose", sa.String(length=30), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(
            ["talent_id"],
            ["talent_records.id"],
            name=op.f("fk_preference_tokens_talent_id_talent_records"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_preference_tokens")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_preference_tokens_token_hash")),
    )
    op.create_index(
        op.f("ix_preference_tokens_talent_id"), "preference_tokens", ["talent_id"], unique=False
    )
    op.create_index(
        op.f("ix_preference_tokens_tenant_id"), "preference_tokens", ["tenant_id"], unique=False
    )
    op.create_table(
        "provenances",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("talent_id", sa.String(length=40), nullable=False),
        sa.Column("source_type", sa.String(length=30), nullable=False),
        sa.Column("batch_id", sa.String(length=40), nullable=True),
        sa.Column("collected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lawful_basis", sa.String(length=30), nullable=False),
        sa.Column("notice_given", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("evidence_ref", sa.String(length=300), nullable=True),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column("fields", postgresql.ARRAY(sa.String()), server_default="{}", nullable=False),
        sa.Column("consent_valid_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(
            ["talent_id"],
            ["talent_records.id"],
            name=op.f("fk_provenances_talent_id_talent_records"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_provenances")),
    )
    op.create_index(op.f("ix_provenances_batch_id"), "provenances", ["batch_id"], unique=False)
    op.create_index(op.f("ix_provenances_talent_id"), "provenances", ["talent_id"], unique=False)
    op.create_index(op.f("ix_provenances_tenant_id"), "provenances", ["tenant_id"], unique=False)
    op.create_table(
        "replies",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("core_message_id", sa.String(length=64), nullable=True),
        sa.Column("enrollment_id", sa.String(length=40), nullable=True),
        sa.Column("campaign_id", sa.String(length=40), nullable=True),
        sa.Column("talent_id", sa.String(length=40), nullable=False),
        sa.Column("channel", sa.String(length=20), nullable=False),
        sa.Column("class", sa.String(length=20), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("classifier_source", sa.String(length=20), nullable=False),
        sa.Column("needs_review", sa.Boolean(), nullable=False),
        sa.Column("human_override", sa.String(length=20), nullable=True),
        sa.Column("snooze_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("assignee_id", sa.String(length=64), nullable=True),
        sa.Column("handled", sa.Boolean(), nullable=False),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(
            ["talent_id"],
            ["talent_records.id"],
            name=op.f("fk_replies_talent_id_talent_records"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_replies")),
        sa.UniqueConstraint("core_message_id", name=op.f("uq_replies_core_message_id")),
    )
    op.create_index(op.f("ix_replies_campaign_id"), "replies", ["campaign_id"], unique=False)
    op.create_index(op.f("ix_replies_enrollment_id"), "replies", ["enrollment_id"], unique=False)
    op.create_index(op.f("ix_replies_talent_id"), "replies", ["talent_id"], unique=False)
    op.create_index("ix_replies_tenant_class", "replies", ["tenant_id", "class"], unique=False)
    op.create_index(op.f("ix_replies_tenant_id"), "replies", ["tenant_id"], unique=False)
    op.create_table(
        "shortlist_items",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("mission_id", sa.String(length=40), nullable=False),
        sa.Column("talent_ref", sa.String(length=80), nullable=True),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("score", sa.Double(), nullable=False),
        sa.Column("headline", sa.String(length=300), nullable=True),
        sa.Column("reasons", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("gaps", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("evidence", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("contactability", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("freshness", sa.String(length=100), nullable=True),
        sa.Column("draft_message", sa.Text(), nullable=True),
        sa.Column("edited_message", sa.Text(), nullable=True),
        sa.Column("decision", sa.String(length=20), nullable=False),
        sa.Column("decided_by", sa.String(length=64), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(
            ["mission_id"],
            ["sourcing_missions.id"],
            name=op.f("fk_shortlist_items_mission_id_sourcing_missions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_shortlist_items")),
        sa.UniqueConstraint(
            "mission_id", "talent_ref", name=op.f("uq_shortlist_items_mission_id_talent_ref")
        ),
    )
    op.create_index(
        op.f("ix_shortlist_items_mission_id"), "shortlist_items", ["mission_id"], unique=False
    )
    op.create_index(
        op.f("ix_shortlist_items_tenant_id"), "shortlist_items", ["tenant_id"], unique=False
    )
    op.create_table(
        "talent_tags",
        sa.Column("talent_id", sa.String(length=40), nullable=False),
        sa.Column("tag_id", sa.String(length=40), nullable=False),
        sa.Column("added_by", sa.String(length=64), nullable=True),
        sa.Column(
            "added_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(
            ["tag_id"], ["tags.id"], name=op.f("fk_talent_tags_tag_id_tags"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["talent_id"],
            ["talent_records.id"],
            name=op.f("fk_talent_tags_talent_id_talent_records"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("talent_id", "tag_id", name=op.f("pk_talent_tags")),
    )
    op.create_index(op.f("ix_talent_tags_tenant_id"), "talent_tags", ["tenant_id"], unique=False)
    op.create_table(
        "talent_versions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("talent_id", sa.String(length=40), nullable=False),
        sa.Column("resume_version", sa.Integer(), nullable=False),
        sa.Column("resume_date", sa.Date(), nullable=True),
        sa.Column("snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("batch_id", sa.String(length=40), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(
            ["talent_id"],
            ["talent_records.id"],
            name=op.f("fk_talent_versions_talent_id_talent_records"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_talent_versions")),
    )
    op.create_index(
        op.f("ix_talent_versions_talent_id"), "talent_versions", ["talent_id"], unique=False
    )
    op.create_index(
        op.f("ix_talent_versions_tenant_id"), "talent_versions", ["tenant_id"], unique=False
    )
    op.create_table(
        "tasks",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("talent_id", sa.String(length=40), nullable=True),
        sa.Column("assignee_id", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=30), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=True),
        sa.Column("source_ref", sa.String(length=80), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["talent_id"],
            ["talent_records.id"],
            name=op.f("fk_tasks_talent_id_talent_records"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tasks")),
    )
    op.create_index(
        "ix_tasks_tenant_assignee_status",
        "tasks",
        ["tenant_id", "assignee_id", "status"],
        unique=False,
    )
    op.create_index(op.f("ix_tasks_tenant_id"), "tasks", ["tenant_id"], unique=False)
    op.create_table(
        "timeline_events",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("talent_id", sa.String(length=40), nullable=False),
        sa.Column("kind", sa.String(length=30), nullable=False),
        sa.Column("ref", sa.String(length=80), nullable=True),
        sa.Column("summary", sa.String(length=1000), nullable=True),
        sa.Column(
            "meta", postgresql.JSONB(astext_type=sa.Text()), server_default="{}", nullable=False
        ),
        sa.Column("actor_id", sa.String(length=64), nullable=True),
        sa.Column(
            "at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(
            ["talent_id"],
            ["talent_records.id"],
            name=op.f("fk_timeline_events_talent_id_talent_records"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_timeline_events")),
    )
    op.create_index(
        op.f("ix_timeline_events_tenant_id"), "timeline_events", ["tenant_id"], unique=False
    )
    op.create_index("ix_timeline_talent_at", "timeline_events", ["talent_id", "at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_timeline_talent_at", table_name="timeline_events")
    op.drop_index(op.f("ix_timeline_events_tenant_id"), table_name="timeline_events")
    op.drop_table("timeline_events")
    op.drop_index(op.f("ix_tasks_tenant_id"), table_name="tasks")
    op.drop_index("ix_tasks_tenant_assignee_status", table_name="tasks")
    op.drop_table("tasks")
    op.drop_index(op.f("ix_talent_versions_tenant_id"), table_name="talent_versions")
    op.drop_index(op.f("ix_talent_versions_talent_id"), table_name="talent_versions")
    op.drop_table("talent_versions")
    op.drop_index(op.f("ix_talent_tags_tenant_id"), table_name="talent_tags")
    op.drop_table("talent_tags")
    op.drop_index(op.f("ix_shortlist_items_tenant_id"), table_name="shortlist_items")
    op.drop_index(op.f("ix_shortlist_items_mission_id"), table_name="shortlist_items")
    op.drop_table("shortlist_items")
    op.drop_index(op.f("ix_replies_tenant_id"), table_name="replies")
    op.drop_index("ix_replies_tenant_class", table_name="replies")
    op.drop_index(op.f("ix_replies_talent_id"), table_name="replies")
    op.drop_index(op.f("ix_replies_enrollment_id"), table_name="replies")
    op.drop_index(op.f("ix_replies_campaign_id"), table_name="replies")
    op.drop_table("replies")
    op.drop_index(op.f("ix_provenances_tenant_id"), table_name="provenances")
    op.drop_index(op.f("ix_provenances_talent_id"), table_name="provenances")
    op.drop_index(op.f("ix_provenances_batch_id"), table_name="provenances")
    op.drop_table("provenances")
    op.drop_index(op.f("ix_preference_tokens_tenant_id"), table_name="preference_tokens")
    op.drop_index(op.f("ix_preference_tokens_talent_id"), table_name="preference_tokens")
    op.drop_table("preference_tokens")
    op.drop_index(op.f("ix_pool_memberships_tenant_id"), table_name="pool_memberships")
    op.drop_index(op.f("ix_pool_memberships_talent_ref"), table_name="pool_memberships")
    op.drop_index(op.f("ix_pool_memberships_pool_id"), table_name="pool_memberships")
    op.drop_table("pool_memberships")
    op.drop_index(op.f("ix_notes_tenant_id"), table_name="notes")
    op.drop_index(op.f("ix_notes_talent_id"), table_name="notes")
    op.drop_table("notes")
    op.drop_index(op.f("ix_import_files_tenant_id"), table_name="import_files")
    op.drop_index(op.f("ix_import_files_batch_id"), table_name="import_files")
    op.drop_table("import_files")
    op.drop_index(op.f("ix_import_chunks_tenant_id"), table_name="import_chunks")
    op.drop_table("import_chunks")
    op.drop_index("ix_enrollments_tenant_talent_at", table_name="enrollments")
    op.drop_index(op.f("ix_enrollments_tenant_id"), table_name="enrollments")
    op.drop_index(op.f("ix_enrollments_talent_id"), table_name="enrollments")
    op.drop_index(op.f("ix_enrollments_campaign_id"), table_name="enrollments")
    op.drop_table("enrollments")
    op.drop_index(op.f("ix_contactability_tenant_id"), table_name="contactability")
    op.drop_table("contactability")
    op.drop_index(op.f("ix_contact_preferences_tenant_id"), table_name="contact_preferences")
    op.drop_index(op.f("ix_contact_preferences_talent_id"), table_name="contact_preferences")
    op.drop_table("contact_preferences")
    op.drop_index(op.f("ix_contact_points_value_hash"), table_name="contact_points")
    op.drop_index(op.f("ix_contact_points_tenant_id"), table_name="contact_points")
    op.drop_index(op.f("ix_contact_points_talent_id"), table_name="contact_points")
    op.drop_table("contact_points")
    op.drop_index(op.f("ix_campaign_steps_tenant_id"), table_name="campaign_steps")
    op.drop_index(op.f("ix_campaign_steps_campaign_id"), table_name="campaign_steps")
    op.drop_table("campaign_steps")
    op.drop_index(op.f("ix_user_settings_tenant_id"), table_name="user_settings")
    op.drop_table("user_settings")
    op.drop_index("ix_talent_records_tenant_status", table_name="talent_records")
    op.drop_index("ix_talent_records_tenant_name_key", table_name="talent_records")
    op.drop_index(op.f("ix_talent_records_tenant_id"), table_name="talent_records")
    op.drop_index(op.f("ix_talent_records_resana_profile_ref"), table_name="talent_records")
    op.drop_index(op.f("ix_talent_records_created_by_batch"), table_name="talent_records")
    op.drop_table("talent_records")
    op.drop_index(op.f("ix_tags_tenant_id"), table_name="tags")
    op.drop_table("tags")
    op.drop_index(op.f("ix_sourcing_missions_tenant_id"), table_name="sourcing_missions")
    op.drop_index(op.f("ix_sourcing_missions_status"), table_name="sourcing_missions")
    op.drop_table("sourcing_missions")
    op.drop_index(op.f("ix_senders_tenant_id"), table_name="senders")
    op.drop_table("senders")
    op.drop_index(op.f("ix_saved_views_tenant_id"), table_name="saved_views")
    op.drop_table("saved_views")
    op.drop_index(op.f("ix_saved_searches_tenant_id"), table_name="saved_searches")
    op.drop_index(op.f("ix_saved_searches_owner_id"), table_name="saved_searches")
    op.drop_table("saved_searches")
    op.drop_table("processed_events")
    op.drop_index(op.f("ix_pools_tenant_id"), table_name="pools")
    op.drop_table("pools")
    op.drop_index(op.f("ix_outreach_suspensions_tenant_id"), table_name="outreach_suspensions")
    op.drop_table("outreach_suspensions")
    op.drop_table("outbox")
    op.drop_index(op.f("ix_outbound_messages_tenant_id"), table_name="outbound_messages")
    op.drop_index(op.f("ix_outbound_messages_talent_id"), table_name="outbound_messages")
    op.drop_index(op.f("ix_outbound_messages_enrollment_id"), table_name="outbound_messages")
    op.drop_index(op.f("ix_outbound_messages_campaign_id"), table_name="outbound_messages")
    op.drop_table("outbound_messages")
    op.drop_index(op.f("ix_org_settings_tenant_id"), table_name="org_settings")
    op.drop_table("org_settings")
    op.drop_index(op.f("ix_off_limits_tenant_id"), table_name="off_limits")
    op.drop_index(op.f("ix_off_limits_company_key"), table_name="off_limits")
    op.drop_table("off_limits")
    op.drop_index("ix_notifications_user", table_name="notifications")
    op.drop_index(op.f("ix_notifications_tenant_id"), table_name="notifications")
    op.drop_table("notifications")
    op.drop_index("ix_network_views_user_at", table_name="network_views")
    op.drop_index(op.f("ix_network_views_tenant_id"), table_name="network_views")
    op.drop_table("network_views")
    op.drop_index(
        "uq_ncr_pending",
        table_name="network_contact_requests",
        postgresql_where="status = 'pending'",
    )
    op.drop_index(
        op.f("ix_network_contact_requests_tenant_id"), table_name="network_contact_requests"
    )
    op.drop_index(
        op.f("ix_network_contact_requests_resana_profile_id"), table_name="network_contact_requests"
    )
    op.drop_table("network_contact_requests")
    op.drop_index(op.f("ix_mission_templates_tenant_id"), table_name="mission_templates")
    op.drop_table("mission_templates")
    op.drop_index(op.f("ix_message_templates_tenant_id"), table_name="message_templates")
    op.drop_table("message_templates")
    op.drop_index(op.f("ix_merge_suggestions_tenant_id"), table_name="merge_suggestions")
    op.drop_index(op.f("ix_merge_suggestions_b"), table_name="merge_suggestions")
    op.drop_index(op.f("ix_merge_suggestions_a"), table_name="merge_suggestions")
    op.drop_table("merge_suggestions")
    op.drop_index(op.f("ix_merge_history_tenant_id"), table_name="merge_history")
    op.drop_index(op.f("ix_merge_history_survivor_id"), table_name="merge_history")
    op.drop_index(op.f("ix_merge_history_merged_id"), table_name="merge_history")
    op.drop_table("merge_history")
    op.drop_index(op.f("ix_import_batches_tenant_id"), table_name="import_batches")
    op.drop_index(op.f("ix_import_batches_status"), table_name="import_batches")
    op.drop_table("import_batches")
    op.drop_index(op.f("ix_idempotency_keys_created_at"), table_name="idempotency_keys")
    op.drop_table("idempotency_keys")
    op.drop_index(op.f("ix_export_jobs_tenant_id"), table_name="export_jobs")
    op.drop_table("export_jobs")
    op.drop_index(op.f("ix_dsr_tasks_tenant_id"), table_name="dsr_tasks")
    op.drop_table("dsr_tasks")
    op.drop_index("ix_campaigns_tenant_status", table_name="campaigns")
    op.drop_index(op.f("ix_campaigns_tenant_id"), table_name="campaigns")
    op.drop_table("campaigns")
    op.drop_index(op.f("ix_audit_log_tenant_id"), table_name="audit_log")
    op.drop_index(op.f("ix_audit_log_at"), table_name="audit_log")
    op.drop_index(op.f("ix_audit_log_actor_id"), table_name="audit_log")
    op.drop_index(op.f("ix_audit_log_action"), table_name="audit_log")
    op.drop_table("audit_log")
