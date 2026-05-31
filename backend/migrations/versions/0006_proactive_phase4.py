"""Phase 4: proactive intelligence, notifications, and actions

Adds five new tables (obligations, notification_schedules, fcm_devices,
action_drafts, notification_audit) and the users.timezone column for
user-local proactive notification scheduling.

notification_audit is append-only (no deleted_at, no updated_at) — mirrors
the Phase 3 qa_sessions audit precedent.

Revision ID: 0006
Revises: 0005
Create Date: 2026-05-22
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg


revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # -------------------------------------------------------------------------
    # users.timezone — user-local TZ for 30/7/1-day scheduling (D-07, RESEARCH
    # §"Time-zone handling"). Mirrors the Phase 2 add-column style from 0003.
    # -------------------------------------------------------------------------
    op.add_column(
        "users",
        sa.Column("timezone", sa.String(), nullable=False, server_default="UTC"),
    )

    # -------------------------------------------------------------------------
    # obligations — canonical persisted obligations derived from EntityCard
    # fields. One row per (document_id, obligation_type) — upserted by scan.
    # -------------------------------------------------------------------------
    op.create_table(
        "obligations",
        sa.Column(
            "id",
            pg.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("document_id", sa.String(), nullable=False),
        sa.Column("obligation_type", sa.String(), nullable=False),
        sa.Column("source_field_name", sa.String(), nullable=False),
        sa.Column("source_field_value", sa.String(), nullable=False),
        sa.Column("source_page_number", sa.Integer(), nullable=True),
        sa.Column("base_date", sa.Date(), nullable=True),
        sa.Column("rule_applied", sa.String(), nullable=False),
        sa.Column("rule_explanation", sa.String(), nullable=False),
        sa.Column("calculated_deadline", sa.Date(), nullable=True),
        sa.Column("display_date", sa.Date(), nullable=False),
        sa.Column("confidence", sa.String(), nullable=False),
        sa.Column("action_prompt", sa.String(), nullable=False),
        sa.Column("urgency_rank", sa.Float(), nullable=False),
        sa.Column("is_dismissed", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("last_seen_in_app_at", pg.TIMESTAMP(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            pg.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.Column(
            "updated_at",
            pg.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.Column("deleted_at", pg.TIMESTAMP(timezone=True), nullable=True),
    )
    op.create_index("idx_obligations_user_id", "obligations", ["user_id"])
    op.create_index(
        "idx_obligations_user_id_display_date",
        "obligations",
        ["user_id", "display_date"],
    )
    op.create_index("idx_obligations_document_id", "obligations", ["document_id"])
    op.create_unique_constraint(
        "uq_obligations_doc_type",
        "obligations",
        ["document_id", "obligation_type"],
    )

    # -------------------------------------------------------------------------
    # notification_schedules — one row per (obligation, reminder_offset).
    # payload_snapshot frozen at schedule creation. Partial index on pending
    # rows accelerates the dispatcher's "due now" query.
    # -------------------------------------------------------------------------
    op.create_table(
        "notification_schedules",
        sa.Column(
            "id",
            pg.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column(
            "obligation_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("obligations.id"),
            nullable=True,
        ),
        sa.Column("document_id", sa.String(), nullable=False),
        sa.Column("event_type", sa.String(), nullable=False),
        sa.Column("scheduled_for", pg.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("dispatched_at", pg.TIMESTAMP(timezone=True), nullable=True),
        sa.Column(
            "dispatch_status",
            sa.String(),
            nullable=False,
            server_default="pending",
        ),
        sa.Column("suppressed_reason", sa.String(), nullable=True),
        sa.Column("payload_snapshot", pg.JSONB(), nullable=False, server_default="{}"),
        sa.Column(
            "created_at",
            pg.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.Column(
            "updated_at",
            pg.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
    )
    op.create_index(
        "idx_notification_schedules_scheduled_for_pending",
        "notification_schedules",
        ["scheduled_for"],
        postgresql_where=sa.text("dispatch_status = 'pending'"),
    )
    op.create_index(
        "idx_notification_schedules_document_id",
        "notification_schedules",
        ["document_id"],
    )
    op.create_index(
        "idx_notification_schedules_obligation_id",
        "notification_schedules",
        ["obligation_id"],
    )

    # -------------------------------------------------------------------------
    # fcm_devices — registered FCM tokens per user. Cascaded only on account
    # deletion (NOT per-document delete).
    # -------------------------------------------------------------------------
    op.create_table(
        "fcm_devices",
        sa.Column(
            "id",
            pg.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("fcm_token", sa.String(), nullable=False),
        sa.Column("device_label", sa.String(), nullable=True),
        sa.Column("os", sa.String(), nullable=False, server_default="android"),
        sa.Column("app_version", sa.String(), nullable=True),
        sa.Column("last_registered_at", pg.TIMESTAMP(timezone=True), nullable=False),
        sa.Column(
            "notification_permission_granted",
            sa.Boolean(),
            nullable=False,
            server_default="false",
        ),
        sa.Column("revoked_at", pg.TIMESTAMP(timezone=True), nullable=True),
    )
    op.create_index("idx_fcm_devices_user_id", "fcm_devices", ["user_id"])
    op.create_unique_constraint(
        "uq_fcm_devices_user_token",
        "fcm_devices",
        ["user_id", "fcm_token"],
    )

    # -------------------------------------------------------------------------
    # action_drafts — optional persistence of grounded action drafts.
    # -------------------------------------------------------------------------
    op.create_table(
        "action_drafts",
        sa.Column(
            "id",
            pg.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("document_id", sa.String(), nullable=False),
        sa.Column("obligation_id", pg.UUID(as_uuid=True), nullable=True),
        sa.Column("action_type", sa.String(), nullable=False),
        sa.Column("generated_text", sa.Text(), nullable=False),
        sa.Column(
            "supporting_chunk_ids",
            pg.JSONB(),
            nullable=False,
            server_default="[]",
        ),
        sa.Column("model_version", sa.String(), nullable=False),
        sa.Column("prompt_version", sa.String(), nullable=False),
        sa.Column(
            "created_at",
            pg.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.Column("deleted_at", pg.TIMESTAMP(timezone=True), nullable=True),
    )
    op.create_index("idx_action_drafts_user_id", "action_drafts", ["user_id"])
    op.create_index(
        "idx_action_drafts_document_id",
        "action_drafts",
        ["document_id"],
    )

    # -------------------------------------------------------------------------
    # notification_audit — APPEND-ONLY. No deleted_at, no updated_at.
    # Mirrors Phase 3 qa_sessions precedent. NEVER UPDATE/DELETE.
    # -------------------------------------------------------------------------
    op.create_table(
        "notification_audit",
        sa.Column(
            "id",
            pg.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column(
            "notification_schedule_id",
            pg.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column("event_type", sa.String(), nullable=False),
        sa.Column("outcome", sa.String(), nullable=False),
        sa.Column("fcm_message_id", sa.String(), nullable=True),
        sa.Column("error_class", sa.String(), nullable=True),
        sa.Column("document_id", sa.String(), nullable=True),
        sa.Column("deep_link", sa.String(), nullable=False),
        sa.Column(
            "created_at",
            pg.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
    )
    op.create_index(
        "idx_notification_audit_user_id",
        "notification_audit",
        ["user_id"],
    )
    op.create_index(
        "idx_notification_audit_created_at",
        "notification_audit",
        ["created_at"],
    )


def downgrade() -> None:
    # Drop in reverse order — indexes first, then tables, then the users column.
    op.drop_index(
        "idx_notification_audit_created_at",
        table_name="notification_audit",
    )
    op.drop_index(
        "idx_notification_audit_user_id",
        table_name="notification_audit",
    )
    op.drop_table("notification_audit")

    op.drop_index("idx_action_drafts_document_id", table_name="action_drafts")
    op.drop_index("idx_action_drafts_user_id", table_name="action_drafts")
    op.drop_table("action_drafts")

    op.drop_constraint("uq_fcm_devices_user_token", "fcm_devices", type_="unique")
    op.drop_index("idx_fcm_devices_user_id", table_name="fcm_devices")
    op.drop_table("fcm_devices")

    op.drop_index(
        "idx_notification_schedules_obligation_id",
        table_name="notification_schedules",
    )
    op.drop_index(
        "idx_notification_schedules_document_id",
        table_name="notification_schedules",
    )
    op.drop_index(
        "idx_notification_schedules_scheduled_for_pending",
        table_name="notification_schedules",
    )
    op.drop_table("notification_schedules")

    op.drop_constraint("uq_obligations_doc_type", "obligations", type_="unique")
    op.drop_index("idx_obligations_document_id", table_name="obligations")
    op.drop_index(
        "idx_obligations_user_id_display_date",
        table_name="obligations",
    )
    op.drop_index("idx_obligations_user_id", table_name="obligations")
    op.drop_table("obligations")

    op.drop_column("users", "timezone")
