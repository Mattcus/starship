"""Quarters: family and friends (people, key dates, gift ideas, get-togethers)

Additive only. The server's startup (create_all) may already have made the tables, so it checks first.
"""
from alembic import op
import sqlalchemy as sa


revision = "0046_people"
down_revision = "0045_home"
branch_labels = None
depends_on = None


def upgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "person" not in tables:
        op.create_table(
            "person",
            sa.Column("room", sa.String(), nullable=False, server_default=""),
            sa.Column("track", sa.String(), nullable=False, server_default="life"),
            sa.Column("owner", sa.String(), nullable=False, server_default="marcus"),
            sa.Column("sharing", sa.String(), nullable=False, server_default="private"),
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("client_id", sa.String(), nullable=False, server_default=""),
            sa.Column("name", sa.String(), nullable=False, server_default=""),
            sa.Column("circle", sa.String(), nullable=False, server_default="family"),
            sa.Column("relationship", sa.String(), nullable=False, server_default=""),
            sa.Column("catchup_days", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("last_in_touch", sa.Date(), nullable=True),
            sa.Column("contact_id", sa.Integer(), nullable=True),
            sa.Column("notes", sa.String(), nullable=False, server_default=""),
            sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("tags", sa.String(), nullable=False, server_default=""),
            sa.Column("source", sa.String(), nullable=False, server_default="phone"),
        )
        op.create_index("ix_person_room", "person", ["room"])
        op.create_index("ix_person_client_id", "person", ["client_id"])
        op.create_index("ix_person_circle", "person", ["circle"])
    if "keydate" not in tables:
        op.create_table(
            "keydate",
            sa.Column("room", sa.String(), nullable=False, server_default=""),
            sa.Column("track", sa.String(), nullable=False, server_default="life"),
            sa.Column("owner", sa.String(), nullable=False, server_default="marcus"),
            sa.Column("sharing", sa.String(), nullable=False, server_default="private"),
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("client_id", sa.String(), nullable=False, server_default=""),
            sa.Column("person_id", sa.Integer(), nullable=True),
            sa.Column("kind", sa.String(), nullable=False, server_default="birthday"),
            sa.Column("title", sa.String(), nullable=False, server_default=""),
            sa.Column("month", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("day", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("year", sa.Integer(), nullable=True),
            sa.Column("warn_days", sa.Integer(), nullable=False, server_default="14"),
            sa.Column("done_year", sa.Integer(), nullable=True),
            sa.Column("notes", sa.String(), nullable=False, server_default=""),
            sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("tags", sa.String(), nullable=False, server_default=""),
            sa.Column("source", sa.String(), nullable=False, server_default="phone"),
        )
        op.create_index("ix_keydate_room", "keydate", ["room"])
        op.create_index("ix_keydate_client_id", "keydate", ["client_id"])
        op.create_index("ix_keydate_person_id", "keydate", ["person_id"])
    if "giftidea" not in tables:
        op.create_table(
            "giftidea",
            sa.Column("room", sa.String(), nullable=False, server_default=""),
            sa.Column("track", sa.String(), nullable=False, server_default="life"),
            sa.Column("owner", sa.String(), nullable=False, server_default="marcus"),
            sa.Column("sharing", sa.String(), nullable=False, server_default="private"),
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("client_id", sa.String(), nullable=False, server_default=""),
            sa.Column("person_id", sa.Integer(), nullable=False),
            sa.Column("text", sa.String(), nullable=False, server_default=""),
            sa.Column("price_cents", sa.Integer(), nullable=True),
            sa.Column("link", sa.String(), nullable=False, server_default=""),
            sa.Column("status", sa.String(), nullable=False, server_default="idea"),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("tags", sa.String(), nullable=False, server_default=""),
            sa.Column("source", sa.String(), nullable=False, server_default="phone"),
        )
        op.create_index("ix_giftidea_room", "giftidea", ["room"])
        op.create_index("ix_giftidea_client_id", "giftidea", ["client_id"])
        op.create_index("ix_giftidea_person_id", "giftidea", ["person_id"])
        op.create_index("ix_giftidea_status", "giftidea", ["status"])
    if "gathering" not in tables:
        op.create_table(
            "gathering",
            sa.Column("room", sa.String(), nullable=False, server_default=""),
            sa.Column("track", sa.String(), nullable=False, server_default="life"),
            sa.Column("owner", sa.String(), nullable=False, server_default="marcus"),
            sa.Column("sharing", sa.String(), nullable=False, server_default="private"),
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("client_id", sa.String(), nullable=False, server_default=""),
            sa.Column("title", sa.String(), nullable=False, server_default=""),
            sa.Column("on", sa.Date(), nullable=True),
            sa.Column("at_time", sa.String(), nullable=False, server_default=""),
            sa.Column("place", sa.String(), nullable=False, server_default=""),
            sa.Column("people", sa.String(), nullable=False, server_default="[]"),
            sa.Column("guests", sa.String(), nullable=False, server_default="[]"),
            sa.Column("notes", sa.String(), nullable=False, server_default=""),
            sa.Column("status", sa.String(), nullable=False, server_default="planned"),
            sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("tags", sa.String(), nullable=False, server_default=""),
            sa.Column("source", sa.String(), nullable=False, server_default="phone"),
        )
        op.create_index("ix_gathering_room", "gathering", ["room"])
        op.create_index("ix_gathering_client_id", "gathering", ["client_id"])
        op.create_index("ix_gathering_on", "gathering", ["on"])
        op.create_index("ix_gathering_status", "gathering", ["status"])


def downgrade() -> None:
    pass  # nothing is ever dropped
