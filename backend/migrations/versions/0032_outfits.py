"""Phase 3 slice D: the outfit engine's inputs.

Additive only: wear history, the engine's style rules, and a dress level on event rules and calendars. The server's
startup (create_all and add_missing_columns) may already have made them, so each step checks first.
"""
from alembic import op
import sqlalchemy as sa


revision = "0032_outfits"
down_revision = "0031_weather"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    for table in ("eventrule", "calendarrole"):
        if table in tables and "dress_level" not in {c["name"] for c in inspector.get_columns(table)}:
            with op.batch_alter_table(table) as batch:
                batch.add_column(sa.Column("dress_level", sa.String(), nullable=False, server_default=""))
    if "wearlog" not in tables:
        op.create_table(
            "wearlog",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("worn_on", sa.String(), nullable=False),
            sa.Column("item_ids", sa.String(), nullable=False, server_default="[]"),
            sa.Column("outfit_id", sa.Integer(), nullable=True),
            sa.Column("source", sa.String(), nullable=False, server_default="pick"),
            sa.Column("client_id", sa.String(), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_wearlog_worn_on", "wearlog", ["worn_on"])
        op.create_index("ix_wearlog_client_id", "wearlog", ["client_id"])
    if "stylerule" not in tables:
        op.create_table(
            "stylerule",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("key", sa.String(), nullable=False),
            sa.Column("value", sa.String(), nullable=False, server_default="null"),
            sa.Column("set_by", sa.String(), nullable=False, server_default="marcus"),
            sa.Column("why", sa.String(), nullable=False, server_default=""),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_stylerule_key", "stylerule", ["key"], unique=True)


def downgrade() -> None:
    # Additive only: never drop Marcus's data.
    pass
