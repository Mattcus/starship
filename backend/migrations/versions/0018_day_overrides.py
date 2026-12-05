"""Phase 1 slice A: per-date day-type overrides and the commute length.

Additive only. Each step checks first, because the server's own startup may already have made them.
"""
from alembic import op
import sqlalchemy as sa


revision = "0018_day_overrides"
down_revision = "0017_rooms_and_tracks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    if "dayoverride" not in tables:
        op.create_table("dayoverride",
                        sa.Column("date_key", sa.String(), primary_key=True),
                        sa.Column("day_type", sa.String(), nullable=False),
                        sa.Column("set_at", sa.DateTime(), nullable=False),
                        sa.Column("source", sa.String(), nullable=False, server_default="marcus"))
    if "schedulesettings" in tables and "commute_minutes" not in {c["name"] for c in inspector.get_columns("schedulesettings")}:
        op.add_column("schedulesettings", sa.Column("commute_minutes", sa.Integer(), nullable=False, server_default="45"))


def downgrade() -> None:
    # Additive only: never drop Marcus's data.
    pass
