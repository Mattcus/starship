"""Phase 3 slice E: saved outfits.

Additive only. The server's startup (create_all) may already have made the table, so it checks first.
"""
from alembic import op
import sqlalchemy as sa


revision = "0033_saved_outfits"
down_revision = "0032_outfits"
branch_labels = None
depends_on = None


def upgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "outfit" not in tables:
        op.create_table(
            "outfit",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("room", sa.String(), nullable=False, server_default=""),
            sa.Column("track", sa.String(), nullable=False, server_default="life"),
            sa.Column("owner", sa.String(), nullable=False, server_default="marcus"),
            sa.Column("sharing", sa.String(), nullable=False, server_default="private"),
            sa.Column("name", sa.String(length=80), nullable=False, server_default=""),
            sa.Column("item_ids", sa.String(), nullable=False, server_default="[]"),
            sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("client_id", sa.String(), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("tags", sa.String(), nullable=False, server_default=""),
            sa.Column("source", sa.String(), nullable=False, server_default="phone"),
        )
        op.create_index("ix_outfit_room", "outfit", ["room"])
        op.create_index("ix_outfit_client_id", "outfit", ["client_id"])


def downgrade() -> None:
    pass  # nothing is dropped
