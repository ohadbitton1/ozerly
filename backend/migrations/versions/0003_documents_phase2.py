"""Phase 2 document schema expansion

Adds Phase 2 columns to documents, chunks, and entity_cards tables.
Preserves table names and existing indexes for deletion_service.py cascade compatibility.

Revision ID: 0003
Revises: 0002
Create Date: 2026-05-16
"""
from alembic import op
import sqlalchemy as sa
import sqlalchemy.dialects.postgresql as pg

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # -------------------------------------------------------------------------
    # documents — add Phase 2 columns
    # -------------------------------------------------------------------------
    op.add_column("documents", sa.Column("display_name", sa.String(), nullable=False, server_default=""))
    op.add_column("documents", sa.Column("original_filename", sa.String(), nullable=False, server_default=""))
    op.add_column("documents", sa.Column("content_type", sa.String(), nullable=False, server_default=""))
    op.add_column("documents", sa.Column("gcs_path", sa.String(), nullable=True))
    op.add_column("documents", sa.Column("thumbnail_gcs_path", sa.String(), nullable=True))
    op.add_column("documents", sa.Column("document_category", sa.String(), nullable=True))
    op.add_column(
        "documents",
        sa.Column(
            "processing_status",
            sa.String(),
            nullable=False,
            server_default="pending_upload",
        ),
    )
    op.add_column("documents", sa.Column("status_detail", sa.String(), nullable=True))
    op.add_column("documents", sa.Column("field_confidence_summary", sa.JSON(), nullable=True))
    op.add_column(
        "documents",
        sa.Column(
            "created_at",
            pg.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
    )
    op.add_column(
        "documents",
        sa.Column(
            "updated_at",
            pg.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
    )
    op.add_column("documents", sa.Column("replaced_by_document_id", sa.String(), nullable=True))

    # Performance indexes for vault list (T-02-06: user-scoped queries)
    op.create_index("idx_documents_user_id", "documents", ["user_id"])
    op.create_index("idx_documents_user_status", "documents", ["user_id", "processing_status"])

    # -------------------------------------------------------------------------
    # chunks — add Phase 2 columns
    # -------------------------------------------------------------------------
    op.add_column("chunks", sa.Column("text", sa.Text(), nullable=True))
    op.add_column("chunks", sa.Column("page_number", sa.Integer(), nullable=True))
    op.add_column("chunks", sa.Column("ocr_confidence", sa.Float(), nullable=True))
    op.add_column("chunks", sa.Column("embedding_model", sa.String(), nullable=True))
    op.add_column("chunks", sa.Column("qdrant_point_id", sa.String(), nullable=True))

    # Performance index for deletion cascade (T-02-06)
    op.create_index("idx_chunks_document_id", "chunks", ["document_id"])

    # -------------------------------------------------------------------------
    # entity_cards — add Phase 2 columns
    # -------------------------------------------------------------------------
    op.add_column("entity_cards", sa.Column("fields_json", sa.JSON(), nullable=True))
    op.add_column(
        "entity_cards",
        sa.Column("card_version", sa.Integer(), nullable=False, server_default="1"),
    )


def downgrade() -> None:
    # entity_cards
    op.drop_column("entity_cards", "card_version")
    op.drop_column("entity_cards", "fields_json")

    # chunks
    op.drop_index("idx_chunks_document_id", table_name="chunks")
    op.drop_column("chunks", "qdrant_point_id")
    op.drop_column("chunks", "embedding_model")
    op.drop_column("chunks", "ocr_confidence")
    op.drop_column("chunks", "page_number")
    op.drop_column("chunks", "text")

    # documents
    op.drop_index("idx_documents_user_status", table_name="documents")
    op.drop_index("idx_documents_user_id", table_name="documents")
    op.drop_column("documents", "replaced_by_document_id")
    op.drop_column("documents", "updated_at")
    op.drop_column("documents", "created_at")
    op.drop_column("documents", "field_confidence_summary")
    op.drop_column("documents", "status_detail")
    op.drop_column("documents", "processing_status")
    op.drop_column("documents", "document_category")
    op.drop_column("documents", "thumbnail_gcs_path")
    op.drop_column("documents", "gcs_path")
    op.drop_column("documents", "content_type")
    op.drop_column("documents", "original_filename")
    op.drop_column("documents", "display_name")
