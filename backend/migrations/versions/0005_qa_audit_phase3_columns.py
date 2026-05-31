"""Phase 3 follow-up: add audit columns for evidence validation and response state

Adds scoped_document_id, validated_passage_ids, answerability, response_state,
and intent columns to qa_sessions so operators can reconstruct any Q&A turn
including the answerability gate and citation validation outcome.

Revision ID: 0005
Revises: 0004
Create Date: 2026-05-20
"""

from alembic import op
import sqlalchemy as sa


revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "qa_sessions",
        sa.Column("scoped_document_id", sa.String(), nullable=True),
    )
    op.create_index(
        "idx_qa_sessions_scoped_document_id",
        "qa_sessions",
        ["scoped_document_id"],
    )
    op.add_column(
        "qa_sessions",
        sa.Column("validated_passage_ids", sa.JSON(), nullable=True),
    )
    op.add_column(
        "qa_sessions",
        sa.Column(
            "answerability",
            sa.String(),
            nullable=False,
            server_default="answerable",
        ),
    )
    op.add_column(
        "qa_sessions",
        sa.Column(
            "response_state",
            sa.String(),
            nullable=False,
            server_default="success",
        ),
    )
    op.add_column(
        "qa_sessions",
        sa.Column("intent", sa.String(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("qa_sessions", "intent")
    op.drop_column("qa_sessions", "response_state")
    op.drop_column("qa_sessions", "answerability")
    op.drop_column("qa_sessions", "validated_passage_ids")
    op.drop_index(
        "idx_qa_sessions_scoped_document_id",
        table_name="qa_sessions",
    )
    op.drop_column("qa_sessions", "scoped_document_id")
