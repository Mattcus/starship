"""Quarters: trips (a trip with bookings, packing and an itinerary)

Additive only. The server's startup (create_all) may already have made the tables, so it checks first.
"""
from alembic import op
import sqlalchemy as sa


revision = "0049_trips"
down_revision = "0048_kids"
branch_labels = None
depends_on = None


def upgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "trip" not in tables:
        op.create_table(
            "trip",
            sa.Column("room", sa.String(), nullable=False, server_default=""),
            sa.Column("track", sa.String(), nullable=False, server_default="life"),
            sa.Column("owner", sa.String(), nullable=False, server_default="marcus"),
            sa.Column("sharing", sa.String(), nullable=False, server_default="private"),
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("client_id", sa.String(), nullable=False, server_default=""),
            sa.Column("title", sa.String(), nullable=False, server_default=""),
            sa.Column("place", sa.String(), nullable=False, server_default=""),
            sa.Column("starts", sa.Date(), nullable=True),
            sa.Column("ends", sa.Date(), nullable=True),
            sa.Column("budget_cents", sa.Integer(), nullable=True),
            sa.Column("goal_id", sa.Integer(), nullable=True),
            sa.Column("climate", sa.String(), nullable=False, server_default=""),
            sa.Column("wet", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("near_home", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("notes", sa.String(), nullable=False, server_default=""),
            sa.Column("status", sa.String(), nullable=False, server_default="planning"),
            sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("tags", sa.String(), nullable=False, server_default=""),
            sa.Column("source", sa.String(), nullable=False, server_default="phone"),
        )
        op.create_index("ix_trip_room", "trip", ["room"])
        op.create_index("ix_trip_client_id", "trip", ["client_id"])
        op.create_index("ix_trip_goal_id", "trip", ["goal_id"])
        op.create_index("ix_trip_status", "trip", ["status"])
    if "tripitem" not in tables:
        op.create_table(
            "tripitem",
            sa.Column("room", sa.String(), nullable=False, server_default=""),
            sa.Column("track", sa.String(), nullable=False, server_default="life"),
            sa.Column("owner", sa.String(), nullable=False, server_default="marcus"),
            sa.Column("sharing", sa.String(), nullable=False, server_default="private"),
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("client_id", sa.String(), nullable=False, server_default=""),
            sa.Column("trip_id", sa.Integer(), nullable=True),
            sa.Column("kind", sa.String(), nullable=False, server_default="packing"),
            sa.Column("title", sa.String(), nullable=False, server_default=""),
            sa.Column("done", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("on", sa.Date(), nullable=True),
            sa.Column("at_time", sa.String(), nullable=False, server_default=""),
            sa.Column("end_time", sa.String(), nullable=False, server_default=""),
            sa.Column("place", sa.String(), nullable=False, server_default=""),
            sa.Column("cost_cents", sa.Integer(), nullable=True),
            sa.Column("ref", sa.String(), nullable=False, server_default=""),
            sa.Column("notes", sa.String(), nullable=False, server_default=""),
            sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("block_id", sa.Integer(), nullable=True),
            sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("tags", sa.String(), nullable=False, server_default=""),
            sa.Column("source", sa.String(), nullable=False, server_default="phone"),
        )
        op.create_index("ix_tripitem_room", "tripitem", ["room"])
        op.create_index("ix_tripitem_client_id", "tripitem", ["client_id"])
        op.create_index("ix_tripitem_trip_id", "tripitem", ["trip_id"])
        op.create_index("ix_tripitem_kind", "tripitem", ["kind"])


def downgrade() -> None:
    pass  # nothing is ever dropped
