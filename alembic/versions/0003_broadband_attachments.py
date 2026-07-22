"""add broadband attachments

Revision ID: 0003_broadband_attachments
Revises: 0002_admin_account
Create Date: 2026-07-19
"""

from alembic import op
import sqlalchemy as sa

revision = "0003_broadband_attachments"
down_revision = "0002_admin_account"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "broadband_attachments",
        sa.Column("broadband_id", sa.String(length=36), nullable=False),
        sa.Column("stored_filename", sa.String(length=64), nullable=False),
        sa.Column("display_name", sa.String(length=255), nullable=False),
        sa.Column("content_type", sa.String(length=32), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["broadband_id"], ["broadbands.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("stored_filename"),
    )
    op.create_index(
        "ix_broadband_attachments_broadband_id",
        "broadband_attachments",
        ["broadband_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_broadband_attachments_broadband_id", table_name="broadband_attachments")
    op.drop_table("broadband_attachments")
