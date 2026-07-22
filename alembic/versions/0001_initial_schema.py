"""initial schema

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-07-19
"""

from alembic import op
import sqlalchemy as sa

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def _timestamp_columns() -> tuple[sa.Column, sa.Column, sa.Column]:
    return (
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
    )


def upgrade() -> None:
    op.create_table(
        "broadbands",
        sa.Column("asset_code", sa.String(length=32), nullable=False),
        sa.Column("account", sa.String(length=128), nullable=True),
        sa.Column("bound_name", sa.String(length=100), nullable=True),
        sa.Column("bound_phone", sa.String(length=32), nullable=True),
        sa.Column("monthly_fee_cents", sa.Integer(), nullable=True),
        sa.Column("carrier", sa.String(length=64), nullable=True),
        sa.Column("encrypted_password", sa.Text(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        *_timestamp_columns(),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_broadbands_asset_code", "broadbands", ["asset_code"], unique=True)

    op.create_table(
        "departments",
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        *_timestamp_columns(),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_table(
        "rooms",
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("room_type", sa.String(length=6), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        *_timestamp_columns(),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_table(
        "assignments",
        sa.Column("broadband_id", sa.String(length=36), nullable=False),
        sa.Column("room_id", sa.String(length=36), nullable=False),
        sa.Column("department_id", sa.String(length=36), nullable=False),
        sa.Column("line_role", sa.String(length=7), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("purpose", sa.String(length=200), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        *_timestamp_columns(),
        sa.ForeignKeyConstraint(["broadband_id"], ["broadbands.id"]),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"]),
        sa.ForeignKeyConstraint(["room_id"], ["rooms.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_assignments_broadband_id", "assignments", ["broadband_id"], unique=False)
    op.create_index("ix_assignments_department_id", "assignments", ["department_id"], unique=False)
    op.create_index("ix_assignments_ends_at", "assignments", ["ends_at"], unique=False)
    op.create_index("ix_assignments_room_id", "assignments", ["room_id"], unique=False)
    op.create_index("ix_assignments_starts_at", "assignments", ["starts_at"], unique=False)

    op.create_table(
        "transfers",
        sa.Column("old_assignment_id", sa.String(length=36), nullable=True),
        sa.Column("new_assignment_id", sa.String(length=36), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("operator_id", sa.String(length=36), nullable=False),
        *_timestamp_columns(),
        sa.ForeignKeyConstraint(["new_assignment_id"], ["assignments.id"]),
        sa.ForeignKeyConstraint(["old_assignment_id"], ["assignments.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_transfers_occurred_at", "transfers", ["occurred_at"], unique=False)

    op.create_table(
        "audit_events",
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("entity_id", sa.String(length=36), nullable=False),
        sa.Column("actor_id", sa.String(length=36), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        *_timestamp_columns(),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("audit_events")
    op.drop_index("ix_transfers_occurred_at", table_name="transfers")
    op.drop_table("transfers")
    op.drop_index("ix_assignments_starts_at", table_name="assignments")
    op.drop_index("ix_assignments_room_id", table_name="assignments")
    op.drop_index("ix_assignments_ends_at", table_name="assignments")
    op.drop_index("ix_assignments_department_id", table_name="assignments")
    op.drop_index("ix_assignments_broadband_id", table_name="assignments")
    op.drop_table("assignments")
    op.drop_table("rooms")
    op.drop_table("departments")
    op.drop_index("ix_broadbands_asset_code", table_name="broadbands")
    op.drop_table("broadbands")
