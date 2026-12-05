"""Phase 1 slice E: Marcus's own mission order, and the phone's id for missions and steps added offline.

Additive only. The server's startup (db.add_missing_columns) may already have added these, so each step checks first.
"""
from alembic import op
import sqlalchemy as sa


revision = "0021_mission_order"
down_revision = "0020_chat_client_ids"
branch_labels = None
depends_on = None

COLUMNS = (
    ("projecttask", "position", sa.Integer(), "0"),
    ("projecttask", "client_id", sa.String(), ""),
    ("missionstep", "client_id", sa.String(), ""),
)


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    for table, name, kind, default in COLUMNS:
        if table in tables and name not in {column["name"] for column in inspector.get_columns(table)}:
            op.add_column(table, sa.Column(name, kind, nullable=False, server_default=default))


def downgrade() -> None:
    # Additive only: never drop Marcus's data.
    pass
