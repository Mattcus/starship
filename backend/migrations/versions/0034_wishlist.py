"""Phase 3 slice F: the wishlist.

Additive only. The server's startup (create_all) may already have made the table, so it checks first.
"""
from alembic import op
import sqlalchemy as sa


revision = "0034_wishlist"
down_revision = "0033_saved_outfits"
branch_labels = None
depends_on = None


def upgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "wishlistitem" not in tables:
        op.create_table(
            "wishlistitem",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("room", sa.String(), nullable=False, server_default=""),
            sa.Column("track", sa.String(), nullable=False, server_default="life"),
            sa.Column("owner", sa.String(), nullable=False, server_default="marcus"),
            sa.Column("sharing", sa.String(), nullable=False, server_default="private"),
            sa.Column("name", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("link", sa.String(), nullable=False, server_default=""),
            sa.Column("note", sa.String(), nullable=False, server_default=""),
            sa.Column("gap_key", sa.String(), nullable=False, server_default=""),
            sa.Column("status", sa.String(), nullable=False, server_default="wanted"),
            sa.Column("client_id", sa.String(), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("tags", sa.String(), nullable=False, server_default=""),
            sa.Column("source", sa.String(), nullable=False, server_default="phone"),
        )
        op.create_index("ix_wishlistitem_room", "wishlistitem", ["room"])
        op.create_index("ix_wishlistitem_status", "wishlistitem", ["status"])
        op.create_index("ix_wishlistitem_client_id", "wishlistitem", ["client_id"])


def downgrade() -> None:
    pass  # nothing is dropped
