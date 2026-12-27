"""add persistent booking seat number

Revision ID: 20261225_002
Revises: 20261224_001
"""
revision = "20261225_002"
down_revision = "20261224_001"
branch_labels = None
depends_on = None

from alembic import op
import sqlalchemy as sa


def upgrade() -> None:
    op.add_column(
        "bookings",
        sa.Column("seat_number", sa.Integer(), nullable=False, server_default="1"),
    )
    op.create_index(
        "uq_active_booking_event_seat",
        "bookings",
        ["event_id", "seat_number"],
        unique=True,
        postgresql_where=sa.text("status IN ('reserved', 'confirmed')"),
    )


def downgrade() -> None:
    op.drop_index("uq_active_booking_event_seat", table_name="bookings")
    op.drop_column("bookings", "seat_number")
