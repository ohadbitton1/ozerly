"""Make users.kms_key_name nullable

Supports user provisioning when Cloud KMS is disabled (settings.kms_enabled=False).
When KMS is unavailable (e.g. local UAT where the Cloud KMS API is not enabled),
a user row is created without a key. Production runs with kms_enabled=True and
continues to populate this column.

Revision ID: 0007
Revises: 0006
Create Date: 2026-05-27
"""

from alembic import op
import sqlalchemy as sa


revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "users",
        "kms_key_name",
        existing_type=sa.String(),
        nullable=True,
    )


def downgrade() -> None:
    op.alter_column(
        "users",
        "kms_key_name",
        existing_type=sa.String(),
        nullable=False,
    )
