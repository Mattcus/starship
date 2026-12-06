"""Phase 4 slice E: meal photos the Cook reads, the dinner plan and the grocery list.

Additive only. The server's startup may already have made the tables and columns, so it checks first.
"""
from alembic import op
import sqlalchemy as sa


revision = "0040_kitchen_plans"
down_revision = "0039_kitchen"
branch_labels = None
depends_on = None


def _placed() -> list[sa.Column]:
    return [sa.Column("room", sa.String(), nullable=False, server_default=""),
            sa.Column("track", sa.String(), nullable=False, server_default="life"),
            sa.Column("owner", sa.String(), nullable=False, server_default="marcus"),
            sa.Column("sharing", sa.String(), nullable=False, server_default="private"),
            sa.Column("tags", sa.String(), nullable=False, server_default="")]


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    have = {column["name"] for column in inspector.get_columns("meallog")}
    for name, column in (("photo", sa.Column("photo", sa.String(), nullable=False, server_default="")),
                         ("ai_state", sa.Column("ai_state", sa.String(), nullable=False, server_default="")),
                         ("ai_items", sa.Column("ai_items", sa.String(), nullable=False, server_default="[]")),
                         ("ai_source", sa.Column("ai_source", sa.String(), nullable=False, server_default="")),
                         ("ai_attempts", sa.Column("ai_attempts", sa.Integer(), nullable=False, server_default="0"))):
        if name not in have:
            op.add_column("meallog", column)
    if "mealplan" not in tables:
        op.create_table(
            "mealplan",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("day", sa.Date(), nullable=False),
            sa.Column("meal", sa.String(), nullable=False, server_default="dinner"),
            sa.Column("recipe_id", sa.Integer(), sa.ForeignKey("recipe.id"), nullable=False),
            sa.Column("serves", sa.Float(), nullable=False, server_default="1"),
            sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("source", sa.String(), nullable=False, server_default="phone"),
            *_placed(),
        )
        op.create_index("ix_mealplan_day", "mealplan", ["day"])
        op.create_index("ix_mealplan_room", "mealplan", ["room"])
    if "groceryitem" not in tables:
        op.create_table(
            "groceryitem",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.String(), nullable=False),
            sa.Column("key", sa.String(), nullable=False, server_default=""),
            sa.Column("amount", sa.String(), nullable=False, server_default=""),
            sa.Column("grams", sa.Float(), nullable=True),
            sa.Column("from_plan", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("ticked", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("client_id", sa.String(), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("source", sa.String(), nullable=False, server_default="phone"),
            *_placed(),
        )
        op.create_index("ix_groceryitem_key", "groceryitem", ["key"])
        op.create_index("ix_groceryitem_client_id", "groceryitem", ["client_id"])
        op.create_index("ix_groceryitem_room", "groceryitem", ["room"])


def downgrade() -> None:
    pass  # nothing is dropped
