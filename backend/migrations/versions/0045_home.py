"""Phase 5 slice B: the home in the Quarters (repeating jobs, projects, the wishlist, warranties, the house shopping list).

Additive only. The server's startup (create_all) may already have made the tables, so it checks first.
"""
from alembic import op
import sqlalchemy as sa


revision = "0045_home"
down_revision = "0044_admin_items"
branch_labels = None
depends_on = None


def upgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "homejob" not in tables:
        op.create_table(
            "homejob",
            sa.Column("room", sa.String(), nullable=False, server_default=""),
            sa.Column("track", sa.String(), nullable=False, server_default="life"),
            sa.Column("owner", sa.String(), nullable=False, server_default="marcus"),
            sa.Column("sharing", sa.String(), nullable=False, server_default="private"),
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("client_id", sa.String(), nullable=False, server_default=""),
            sa.Column("title", sa.String(), nullable=False, server_default=""),
            sa.Column("every_days", sa.Integer(), nullable=False, server_default="7"),
            sa.Column("next_due", sa.Date(), nullable=True),
            sa.Column("last_done", sa.Date(), nullable=True),
            sa.Column("warn_days", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("evening_before", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("notes", sa.String(), nullable=False, server_default=""),
            sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("tags", sa.String(), nullable=False, server_default=""),
            sa.Column("source", sa.String(), nullable=False, server_default="phone"),
        )
        op.create_index("ix_homejob_room", "homejob", ["room"])
        op.create_index("ix_homejob_client_id", "homejob", ["client_id"])
        op.create_index("ix_homejob_next_due", "homejob", ["next_due"])
    if "homeproject" not in tables:
        op.create_table(
            "homeproject",
            sa.Column("room", sa.String(), nullable=False, server_default=""),
            sa.Column("track", sa.String(), nullable=False, server_default="life"),
            sa.Column("owner", sa.String(), nullable=False, server_default="marcus"),
            sa.Column("sharing", sa.String(), nullable=False, server_default="private"),
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("client_id", sa.String(), nullable=False, server_default=""),
            sa.Column("title", sa.String(), nullable=False, server_default=""),
            sa.Column("steps", sa.String(), nullable=False, server_default="[]"),
            sa.Column("budget_cents", sa.Integer(), nullable=True),
            sa.Column("notes", sa.String(), nullable=False, server_default=""),
            sa.Column("status", sa.String(), nullable=False, server_default="open"),
            sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("tags", sa.String(), nullable=False, server_default=""),
            sa.Column("source", sa.String(), nullable=False, server_default="phone"),
        )
        op.create_index("ix_homeproject_room", "homeproject", ["room"])
        op.create_index("ix_homeproject_client_id", "homeproject", ["client_id"])
        op.create_index("ix_homeproject_status", "homeproject", ["status"])
    if "wishitem" not in tables:
        op.create_table(
            "wishitem",
            sa.Column("room", sa.String(), nullable=False, server_default=""),
            sa.Column("track", sa.String(), nullable=False, server_default="life"),
            sa.Column("owner", sa.String(), nullable=False, server_default="marcus"),
            sa.Column("sharing", sa.String(), nullable=False, server_default="private"),
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("client_id", sa.String(), nullable=False, server_default=""),
            sa.Column("title", sa.String(), nullable=False, server_default=""),
            sa.Column("for_person", sa.String(), nullable=False, server_default="home"),
            sa.Column("price_cents", sa.Integer(), nullable=True),
            sa.Column("link", sa.String(), nullable=False, server_default=""),
            sa.Column("notes", sa.String(), nullable=False, server_default=""),
            sa.Column("goal_id", sa.Integer(), nullable=True),
            sa.Column("status", sa.String(), nullable=False, server_default="wanted"),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("tags", sa.String(), nullable=False, server_default=""),
            sa.Column("source", sa.String(), nullable=False, server_default="phone"),
        )
        op.create_index("ix_wishitem_room", "wishitem", ["room"])
        op.create_index("ix_wishitem_client_id", "wishitem", ["client_id"])
        op.create_index("ix_wishitem_for_person", "wishitem", ["for_person"])
        op.create_index("ix_wishitem_status", "wishitem", ["status"])
    if "warranty" not in tables:
        op.create_table(
            "warranty",
            sa.Column("room", sa.String(), nullable=False, server_default=""),
            sa.Column("track", sa.String(), nullable=False, server_default="life"),
            sa.Column("owner", sa.String(), nullable=False, server_default="marcus"),
            sa.Column("sharing", sa.String(), nullable=False, server_default="private"),
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("client_id", sa.String(), nullable=False, server_default=""),
            sa.Column("item", sa.String(), nullable=False, server_default=""),
            sa.Column("bought_at", sa.String(), nullable=False, server_default=""),
            sa.Column("bought_on", sa.Date(), nullable=True),
            sa.Column("ends_on", sa.Date(), nullable=True),
            sa.Column("link", sa.String(), nullable=False, server_default=""),
            sa.Column("notes", sa.String(), nullable=False, server_default=""),
            sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("tags", sa.String(), nullable=False, server_default=""),
            sa.Column("source", sa.String(), nullable=False, server_default="phone"),
        )
        op.create_index("ix_warranty_room", "warranty", ["room"])
        op.create_index("ix_warranty_client_id", "warranty", ["client_id"])
        op.create_index("ix_warranty_ends_on", "warranty", ["ends_on"])
    if "shoppingitem" not in tables:
        op.create_table(
            "shoppingitem",
            sa.Column("room", sa.String(), nullable=False, server_default=""),
            sa.Column("track", sa.String(), nullable=False, server_default="life"),
            sa.Column("owner", sa.String(), nullable=False, server_default="marcus"),
            sa.Column("sharing", sa.String(), nullable=False, server_default="private"),
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("client_id", sa.String(), nullable=False, server_default=""),
            sa.Column("name", sa.String(), nullable=False, server_default=""),
            sa.Column("amount", sa.String(), nullable=False, server_default=""),
            sa.Column("ticked", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("tags", sa.String(), nullable=False, server_default=""),
            sa.Column("source", sa.String(), nullable=False, server_default="phone"),
        )
        op.create_index("ix_shoppingitem_room", "shoppingitem", ["room"])
        op.create_index("ix_shoppingitem_client_id", "shoppingitem", ["client_id"])


def downgrade() -> None:
    pass  # nothing is ever dropped
