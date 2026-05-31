"""Phase 3 Q&A audit and configuration tables

Adds qa_sessions (append-only audit), confidence_thresholds (operator-configurable),
and qa_incidents (incident log) tables.

Revision ID: 0004
Revises: 0003
Create Date: 2026-05-18
"""

from alembic import op
import sqlalchemy as sa
import sqlalchemy.dialects.postgresql as pg

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # qa_sessions - append-only Q&A audit log (OPS-01, D-12)
    op.create_table(
        "qa_sessions",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("session_id", sa.String(), nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("query", sa.Text(), nullable=False),
        sa.Column("retrieved_passage_ids", sa.JSON(), nullable=False),
        sa.Column("answer_text", sa.Text(), nullable=False),
        sa.Column("model_version", sa.String(), nullable=False),
        sa.Column("prompt_version", sa.String(), nullable=False),
        sa.Column("confidence_flag", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("warning_state", sa.String(), nullable=False, server_default="none"),
        sa.Column("ocr_confidence_min", sa.Float(), nullable=True),
        sa.Column("from_cache", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", pg.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text("NOW()")),
    )
    op.create_index("idx_qa_sessions_session_id", "qa_sessions", ["session_id"])
    op.create_index("idx_qa_sessions_user_id", "qa_sessions", ["user_id"])

    # confidence_thresholds - operator-tunable per category (OPS-03, D-13)
    op.create_table(
        "confidence_thresholds",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("category", sa.String(), nullable=False),
        sa.Column("query_type", sa.String(), nullable=True),
        sa.Column("low_threshold", sa.Float(), nullable=False, server_default="0.4"),
        sa.Column("high_threshold", sa.Float(), nullable=False, server_default="0.75"),
    )

    # qa_incidents - operator incident tracking (OPS-04, D-14)
    op.create_table(
        "qa_incidents",
        sa.Column("incident_id", pg.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("session_id", sa.String(), nullable=True),
        sa.Column("category", sa.String(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("severity", sa.String(), nullable=False),
        sa.Column("created_by", sa.String(), nullable=False),
        sa.Column("created_at", pg.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text("NOW()")),
    )
    op.create_index("idx_qa_incidents_session_id", "qa_incidents", ["session_id"])


def downgrade() -> None:
    op.drop_index("idx_qa_incidents_session_id", table_name="qa_incidents")
    op.drop_table("qa_incidents")
    op.drop_table("confidence_thresholds")
    op.drop_index("idx_qa_sessions_user_id", table_name="qa_sessions")
    op.drop_index("idx_qa_sessions_session_id", table_name="qa_sessions")
    op.drop_table("qa_sessions")
