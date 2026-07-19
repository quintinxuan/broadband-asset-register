"""add broadband attachments

Revision ID: 0003_broadband_attachments
Revises: 0002_admin_account
Create Date: 2026-07-19
"""

from alembic import op

from app.models.attachment import BroadbandAttachment

revision = "0003_broadband_attachments"
down_revision = "0002_admin_account"
branch_labels = None
depends_on = None


def upgrade() -> None:
    BroadbandAttachment.__table__.create(bind=op.get_bind())


def downgrade() -> None:
    BroadbandAttachment.__table__.drop(bind=op.get_bind())
