"""Phase 1 slice C: remember the phone's id for each message Marcus sends, so a resent one isn't answered twice.

Additive only. The server's startup (db.add_missing_columns) may already have added these, so each step checks first.
"""
from alembic import op
import sqlalchemy as sa


revision = "0020_chat_client_ids"
down_revision = "0019_inbox_and_feedback"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    for table in ("chatmessage", "teamchatmessage"):
        if table in tables and "client_id" not in {column["name"] for column in inspector.get_columns(table)}:
            op.add_column(table, sa.Column("client_id", sa.String(), nullable=False, server_default=""))


def downgrade() -> None:
    # Additive only: never drop Marcus's data.
    pass
