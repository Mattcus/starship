"""Phase 3 slice A: the Wardrobe's closet catalogue.

Additive only: one new table. The server's startup (create_all) may already have made it, so it checks first.
"""
from alembic import op
import sqlalchemy as sa


revision = "0029_wardrobe"
down_revision = "0028_paid_work"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "wardrobeitem" in set(sa.inspect(op.get_bind()).get_table_names()):
        return
    op.create_table(
        "wardrobeitem",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(), nullable=False, server_default=""),
        sa.Column("photo", sa.String(), nullable=False, server_default=""),
        sa.Column("layer", sa.String(), nullable=False, server_default=""),
        sa.Column("category", sa.String(), nullable=False, server_default=""),
        sa.Column("colours", sa.String(), nullable=False, server_default="[]"),
        sa.Column("warmth", sa.Integer(), nullable=True),
        sa.Column("formality", sa.Integer(), nullable=True),
        sa.Column("rain_ok", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("seasons", sa.String(), nullable=False, server_default="[]"),
        sa.Column("comfort", sa.Integer(), nullable=True),
        sa.Column("favourite", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("status", sa.String(), nullable=False, server_default="available"),
        sa.Column("tag_state", sa.String(), nullable=False, server_default="needs_tags"),
        sa.Column("notes", sa.String(), nullable=False, server_default=""),
        sa.Column("room", sa.String(), nullable=False, server_default=""),
        sa.Column("track", sa.String(), nullable=False, server_default="life"),
        sa.Column("owner", sa.String(), nullable=False, server_default="marcus"),
        sa.Column("sharing", sa.String(), nullable=False, server_default="private"),
        sa.Column("client_id", sa.String(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("tags", sa.String(), nullable=False, server_default=""),
        sa.Column("source", sa.String(), nullable=False, server_default="phone"),
    )
    for column in ("layer", "status", "tag_state", "client_id", "room"):
        op.create_index(f"ix_wardrobeitem_{column}", "wardrobeitem", [column])


def downgrade() -> None:
    # Additive only: never drop Marcus's data.
    pass
