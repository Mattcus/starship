"""Phase 4 plan editor: places Marcus trains and the equipment each has.

Additive only. The server's startup (create_all) may already have made the table, so it checks first.
"""
from alembic import op
import sqlalchemy as sa


revision = "0043_gym_places"
down_revision = "0042_build"
branch_labels = None
depends_on = None


def upgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "gymplace" not in tables:
        op.create_table(
            "gymplace",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("key", sa.String(), nullable=False),
            sa.Column("name", sa.String(), nullable=False, server_default=""),
            sa.Column("kind", sa.String(), nullable=False, server_default="gym"),
            sa.Column("equipment", sa.String(), nullable=False, server_default="[]"),
            sa.Column("today", sa.Date(), nullable=True),
            sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("source", sa.String(), nullable=False, server_default="phone"),
            sa.Column("room", sa.String(), nullable=False, server_default=""),
            sa.Column("track", sa.String(), nullable=False, server_default="life"),
            sa.Column("owner", sa.String(), nullable=False, server_default="marcus"),
            sa.Column("sharing", sa.String(), nullable=False, server_default="private"),
            sa.Column("tags", sa.String(), nullable=False, server_default=""),
        )
        op.create_index("ix_gymplace_key", "gymplace", ["key"])
        op.create_index("ix_gymplace_room", "gymplace", ["room"])


def downgrade() -> None:
    pass  # nothing is ever dropped
