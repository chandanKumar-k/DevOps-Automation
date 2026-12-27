"""allow multiple active seats per user

Revision ID: 20261225_003
Revises: 20261225_002
"""
revision = "20261225_003"
down_revision = "20261225_002"
branch_labels = None
depends_on = None

from alembic import op


def upgrade() -> None:
    op.drop_index("uq_active_booking_event_user", table_name="bookings")


def downgrade() -> None:
    op.create_index(
        "uq_active_booking_event_user",
        "bookings",
        ["event_id", "user_id"],
        unique=True,
        postgresql_where="status IN ('reserved', 'confirmed')",
    )
