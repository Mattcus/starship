"""Phase 4 slice A: calm mode and check-ins (the Observatory).

Additive only. The server's startup (create_all) may already have made the tables, so it checks first.
"""
from alembic import op
import sqlalchemy as sa


revision = "0036_observatory"
down_revision = "0035_piece_look"
branch_labels = None
depends_on = None


def upgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "calmperiod" not in tables:
        op.create_table(
            "calmperiod",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("kind", sa.String(), nullable=False, server_default="hour"),
            sa.Column("started_at", sa.DateTime(), nullable=False),
            sa.Column("until", sa.DateTime(), nullable=False),
            sa.Column("ended_at", sa.DateTime(), nullable=True),
            sa.Column("client_id", sa.String(), nullable=False, server_default=""),
        )
        op.create_index("ix_calmperiod_until", "calmperiod", ["until"])
        op.create_index("ix_calmperiod_client_id", "calmperiod", ["client_id"])
    if "checkin" not in tables:
        op.create_table(
            "checkin",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("room", sa.String(), nullable=False, server_default=""),
            sa.Column("track", sa.String(), nullable=False, server_default="life"),
            sa.Column("owner", sa.String(), nullable=False, server_default="marcus"),
            sa.Column("sharing", sa.String(), nullable=False, server_default="private"),
            sa.Column("mood", sa.Integer(), nullable=False),
            sa.Column("energy", sa.Integer(), nullable=False),
            sa.Column("note", sa.String(), nullable=False, server_default=""),
            sa.Column("client_id", sa.String(), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("tags", sa.String(), nullable=False, server_default=""),
            sa.Column("source", sa.String(), nullable=False, server_default="phone"),
        )
        op.create_index("ix_checkin_room", "checkin", ["room"])
        op.create_index("ix_checkin_client_id", "checkin", ["client_id"])
        op.create_index("ix_checkin_created_at", "checkin", ["created_at"])


def downgrade() -> None:
    pass  # nothing is dropped
