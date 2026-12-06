"""Phase 4 slice B: the captain's log, Marcus's own wins, and the Observatory's settings (wind-down, log prompt).

Additive only. The server's startup (create_all) may already have made the tables, so it checks first.
"""
from alembic import op
import sqlalchemy as sa


revision = "0037_captains_log"
down_revision = "0036_observatory"
branch_labels = None
depends_on = None


def _shared() -> list:
    return [
        sa.Column("room", sa.String(), nullable=False, server_default=""),
        sa.Column("track", sa.String(), nullable=False, server_default="life"),
        sa.Column("owner", sa.String(), nullable=False, server_default="marcus"),
        sa.Column("sharing", sa.String(), nullable=False, server_default="private"),
        sa.Column("tags", sa.String(), nullable=False, server_default=""),
        sa.Column("source", sa.String(), nullable=False, server_default="phone"),
    ]


def upgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "logentry" not in tables:
        op.create_table(
            "logentry",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("text", sa.String(length=4000), nullable=False, server_default=""),
            sa.Column("day", sa.Date(), nullable=False),
            sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("client_id", sa.String(), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            *_shared(),
        )
        op.create_index("ix_logentry_day", "logentry", ["day"])
        op.create_index("ix_logentry_room", "logentry", ["room"])
        op.create_index("ix_logentry_client_id", "logentry", ["client_id"])
    if "win" not in tables:
        op.create_table(
            "win",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("title", sa.String(length=200), nullable=False, server_default=""),
            sa.Column("day", sa.Date(), nullable=False),
            sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("client_id", sa.String(), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            *_shared(),
        )
        op.create_index("ix_win_day", "win", ["day"])
        op.create_index("ix_win_room", "win", ["room"])
        op.create_index("ix_win_client_id", "win", ["client_id"])
    if "observatorysettings" not in tables:
        op.create_table(
            "observatorysettings",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("winddown_time", sa.String(), nullable=False, server_default=""),
            sa.Column("winddown_routine_id", sa.Integer(), nullable=True),
            sa.Column("log_prompt", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("log_prompt_hidden_on", sa.Date(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )


def downgrade() -> None:
    pass  # nothing is dropped
