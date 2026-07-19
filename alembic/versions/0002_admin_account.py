"""add singleton administrator account

Revision ID: 0002_admin_account
Revises: 0001_initial_schema
Create Date: 2026-07-19
"""

from alembic import op

from app.models.admin import Admin

revision = "0002_admin_account"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    Admin.__table__.create(bind=op.get_bind())


def downgrade() -> None:
    Admin.__table__.drop(bind=op.get_bind())
