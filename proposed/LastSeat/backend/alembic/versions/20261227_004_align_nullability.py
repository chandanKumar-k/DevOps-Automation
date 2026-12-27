"""Match PostgreSQL nullability to the ORM. Never invent values for old rows."""
from alembic import op

revision = "20261227_004"
down_revision = "20261225_003"
branch_labels = None
depends_on = None

columns = {
    "bookings": ("created_at", "updated_at"),
    "events": ("description", "category", "created_at"),
    "users": ("is_admin", "created_at"),
    "waiting_list": ("created_at",),
}


def upgrade():
    for table, names in columns.items():
        for name in names:
            op.alter_column(table, name, nullable=False)


def downgrade():
    for table, names in columns.items():
        for name in names:
            op.alter_column(table, name, nullable=True)
