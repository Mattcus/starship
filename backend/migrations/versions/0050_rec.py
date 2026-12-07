"""Rec Room: the watch/play/read list and the release tracker's cache

Additive only. The server's startup (create_all) may already have made the tables, so it checks first.
"""
from alembic import op
import sqlalchemy as sa


revision = "0050_rec"
down_revision = "0049_trips"
branch_labels = None
depends_on = None


def upgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "recitem" not in tables:
        op.create_table(
            "recitem",
            sa.Column("room", sa.String(), nullable=False, server_default=""),
            sa.Column("track", sa.String(), nullable=False, server_default="life"),
            sa.Column("owner", sa.String(), nullable=False, server_default="marcus"),
            sa.Column("sharing", sa.String(), nullable=False, server_default="private"),
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("client_id", sa.String(), nullable=False, server_default=""),
            sa.Column("kind", sa.String(), nullable=False, server_default="show"),
            sa.Column("title", sa.String(), nullable=False, server_default=""),
            sa.Column("status", sa.String(), nullable=False, server_default="want"),
            sa.Column("minutes", sa.Integer(), nullable=True),
            sa.Column("episodes", sa.Integer(), nullable=True),
            sa.Column("season", sa.Integer(), nullable=True),
            sa.Column("episode", sa.Integer(), nullable=True),
            sa.Column("percent", sa.Integer(), nullable=True),
            sa.Column("chapter", sa.String(), nullable=False, server_default=""),
            sa.Column("effort", sa.String(), nullable=False, server_default="easy"),
            sa.Column("rating", sa.Integer(), nullable=True),
            sa.Column("genres", sa.String(), nullable=False, server_default="[]"),
            sa.Column("people", sa.String(), nullable=False, server_default="[]"),
            sa.Column("year", sa.Integer(), nullable=True),
            sa.Column("external", sa.String(), nullable=False, server_default=""),
            sa.Column("started_on", sa.Date(), nullable=True),
            sa.Column("finished_on", sa.Date(), nullable=True),
            sa.Column("notes", sa.String(), nullable=False, server_default=""),
            sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("tags", sa.String(), nullable=False, server_default=""),
            sa.Column("source", sa.String(), nullable=False, server_default="phone"),
        )
        op.create_index("ix_recitem_room", "recitem", ["room"])
        op.create_index("ix_recitem_client_id", "recitem", ["client_id"])
        op.create_index("ix_recitem_kind", "recitem", ["kind"])
        op.create_index("ix_recitem_status", "recitem", ["status"])
        op.create_index("ix_recitem_external", "recitem", ["external"])
    if "releasewatch" not in tables:
        op.create_table(
            "releasewatch",
            sa.Column("room", sa.String(), nullable=False, server_default=""),
            sa.Column("track", sa.String(), nullable=False, server_default="life"),
            sa.Column("owner", sa.String(), nullable=False, server_default="marcus"),
            sa.Column("sharing", sa.String(), nullable=False, server_default="private"),
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("external", sa.String(), nullable=False, server_default=""),
            sa.Column("kind", sa.String(), nullable=False, server_default="film"),
            sa.Column("title", sa.String(), nullable=False, server_default=""),
            sa.Column("shelf", sa.String(), nullable=False, server_default="like"),
            sa.Column("release_on", sa.Date(), nullable=True),
            sa.Column("reason", sa.String(), nullable=False, server_default=""),
            sa.Column("genres", sa.String(), nullable=False, server_default="[]"),
            sa.Column("year", sa.Integer(), nullable=True),
            sa.Column("minutes", sa.Integer(), nullable=True),
            sa.Column("state", sa.String(), nullable=False, server_default="new"),
            sa.Column("checked_at", sa.DateTime(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("tags", sa.String(), nullable=False, server_default=""),
            sa.Column("source", sa.String(), nullable=False, server_default="rule:releases"),
        )
        op.create_index("ix_releasewatch_room", "releasewatch", ["room"])
        op.create_index("ix_releasewatch_external", "releasewatch", ["external"])
        op.create_index("ix_releasewatch_shelf", "releasewatch", ["shelf"])
        op.create_index("ix_releasewatch_state", "releasewatch", ["state"])


def downgrade() -> None:
    pass  # nothing is ever dropped
