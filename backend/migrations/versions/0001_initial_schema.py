"""Initial schema: users + deletion_audit_log + append-only trigger

Revision ID: 0001
Revises:
Create Date: 2026-05-15
"""
from alembic import op
import sqlalchemy as sa
import sqlalchemy.dialects.postgresql as pg

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(), primary_key=True, nullable=False),
        sa.Column("email", sa.String(), nullable=False),
        sa.Column("created_at", pg.TIMESTAMP(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.Column("updated_at", pg.TIMESTAMP(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.Column("deleted_at", pg.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("kms_key_name", sa.String(), nullable=False),
        sa.Column("vault_version", sa.Integer(), server_default=sa.text("0"), nullable=False),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "deletion_audit_log",
        sa.Column(
            "id",
            sa.dialects.postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            primary_key=True,
            nullable=False,
        ),
        sa.Column("entity_type", sa.String(), nullable=False),
        sa.Column("entity_id", sa.String(), nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("deleted_at", pg.TIMESTAMP(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.Column("deleted_by", sa.String(), nullable=False),
        sa.Column("pre_deletion_embedding_count", sa.Integer(), nullable=False),
        sa.Column("storage_paths_deleted", sa.JSON(), nullable=False),
        sa.Column("kms_key_destroyed", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("audit_hash", sa.String(), nullable=False),
    )
    op.create_index("ix_deletion_audit_log_user_id", "deletion_audit_log", ["user_id"])

    op.execute("""
CREATE OR REPLACE FUNCTION prevent_audit_log_modification()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'deletion_audit_log is append-only. Modifications are not permitted.';
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;
""")

    op.execute("""
CREATE TRIGGER enforce_audit_log_append_only
    BEFORE UPDATE OR DELETE ON deletion_audit_log
    FOR EACH ROW EXECUTE FUNCTION prevent_audit_log_modification();
""")


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS enforce_audit_log_append_only ON deletion_audit_log;")
    op.execute("DROP FUNCTION IF EXISTS prevent_audit_log_modification;")
    op.drop_table("deletion_audit_log")
    op.drop_table("users")
