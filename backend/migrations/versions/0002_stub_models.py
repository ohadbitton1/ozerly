"""Stub models for Phase 1 deletion cascade targets

Revision ID: 0002
Revises: 0001
Create Date: 2026-05-15
"""
from alembic import op
import sqlalchemy as sa
import sqlalchemy.dialects.postgresql as pg

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "documents",
        sa.Column("id", sa.String(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("file_extension", sa.String(), nullable=False, server_default="pdf"),
        sa.Column("deleted_at", pg.TIMESTAMP(timezone=True), nullable=True),
    )
    op.create_index("ix_documents_user_id", "documents", ["user_id"])

    op.create_table(
        "chunks",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("document_id", sa.String(), nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
    )
    op.create_index("ix_chunks_document_id", "chunks", ["document_id"])
    op.create_index("ix_chunks_user_id", "chunks", ["user_id"])

    op.create_table(
        "entity_cards",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("document_id", sa.String(), nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
    )
    op.create_index("ix_entity_cards_document_id", "entity_cards", ["document_id"])
    op.create_index("ix_entity_cards_user_id", "entity_cards", ["user_id"])

    op.create_table(
        "session_passages",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("document_id", sa.String(), nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
    )
    op.create_index("ix_session_passages_document_id", "session_passages", ["document_id"])
    op.create_index("ix_session_passages_user_id", "session_passages", ["user_id"])


def downgrade() -> None:
    op.drop_table("session_passages")
    op.drop_table("entity_cards")
    op.drop_table("chunks")
    op.drop_table("documents")
