"""Starship 2.0: shared room/track fields, the room and device tables, and crew seats.

Additive only (decision D5). Each step checks first, because the server's own startup
(db.add_missing_columns) may already have added some of these.
"""
from alembic import op
import sqlalchemy as sa


revision = "0017_rooms_and_tracks"
down_revision = "0016_opportunity_candidates"
branch_labels = None
depends_on = None

PLACED = ("project", "projecttask", "goal", "commitment", "nudge", "memory", "opportunity", "contact", "invoice",
          "receivedincome", "calendarevent", "proposedblock")
SHARED = (("room", ""), ("track", "life"), ("tags", ""), ("source", "manual"), ("owner", "marcus"), ("sharing", "private"))
SOURCE_DEFAULTS = {"calendarevent": "calendar"}
CREW = (("seat", sa.String(), ""), ("home_room", sa.String(), ""), ("roams", sa.Boolean(), "0"),
        ("avatar_spec", sa.String(), "{}"), ("avatar_upload", sa.String(), ""))


def _columns(inspector, table: str) -> set[str]:
    return {column["name"] for column in inspector.get_columns(table)}


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    for table in PLACED:
        if table not in tables:
            continue
        present = _columns(inspector, table)
        for name, default in SHARED:
            if name in present:
                continue
            if name == "source":
                default = SOURCE_DEFAULTS.get(table, default)
            op.add_column(table, sa.Column(name, sa.String(), nullable=False, server_default=default))
        existing_indexes = {index["name"] for index in inspector.get_indexes(table)}
        if f"ix_{table}_room" not in existing_indexes:
            op.create_index(f"ix_{table}_room", table, ["room"])
    if "crewmember" in tables:
        present = _columns(inspector, "crewmember")
        for name, column_type, default in CREW:
            if name not in present:
                op.add_column("crewmember", sa.Column(name, column_type, nullable=False, server_default=default))
    if "room" not in tables:
        op.create_table(
            "room",
            sa.Column("key", sa.String(), primary_key=True),
            sa.Column("name", sa.String(), nullable=False),
            sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("state", sa.String(), nullable=False, server_default="on"),
            sa.Column("crew_seat", sa.String(), nullable=True),
            sa.Column("crew_member_id", sa.Integer(), sa.ForeignKey("crewmember.id"), nullable=True),
            sa.Column("theme", sa.String(), nullable=False, server_default="{}"),
            sa.Column("modules", sa.String(), nullable=False, server_default="[]"),
            sa.Column("setup_status", sa.String(), nullable=False, server_default="not_started"),
            sa.Column("glance", sa.String(), nullable=False, server_default="{}"),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_room_position", "room", ["position"])
    if "device" not in tables:
        op.create_table(
            "device",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.String(length=120), nullable=False, server_default="iPhone"),
            sa.Column("token_hash", sa.String(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("last_seen_at", sa.DateTime(), nullable=True),
            sa.Column("revoked", sa.Boolean(), nullable=False, server_default="0"),
        )
        op.create_index("ix_device_token_hash", "device", ["token_hash"], unique=True)
    # Rooms are seeded and existing records placed by app code (rooms.seed at startup,
    # scripts/backfill_rooms.py for room/track), so the dry run can be checked first.


def downgrade() -> None:
    # Additive only: never drop columns holding Marcus's data. The new tables can go.
    op.drop_table("device")
    op.drop_table("room")
