"""initial schema

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-07-19
"""

from alembic import op

from app.models import allocation, audit, broadband, catalog  # noqa: F401
from app.models.base import Base

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None

INITIAL_TABLES = (
    "broadbands",
    "departments",
    "rooms",
    "assignments",
    "transfers",
    "audit_events",
)


def upgrade() -> None:
    bind = op.get_bind()
    for table_name in INITIAL_TABLES:
        Base.metadata.tables[table_name].create(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    for table_name in reversed(INITIAL_TABLES):
        Base.metadata.tables[table_name].drop(bind=bind)
