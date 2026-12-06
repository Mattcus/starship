"""Phase 4 slice D: the Kitchen's energy budget, foods, the meal log and saved meals.

Additive only. The server's startup (create_all) may already have made the tables, so it checks first.
"""
from alembic import op
import sqlalchemy as sa


revision = "0039_kitchen"
down_revision = "0038_health_days"
branch_labels = None
depends_on = None


def _placed() -> list[sa.Column]:
    return [sa.Column("room", sa.String(), nullable=False, server_default=""),
            sa.Column("track", sa.String(), nullable=False, server_default="life"),
            sa.Column("owner", sa.String(), nullable=False, server_default="marcus"),
            sa.Column("sharing", sa.String(), nullable=False, server_default="private"),
            sa.Column("tags", sa.String(), nullable=False, server_default="")]


def upgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "energyprofile" not in tables:
        op.create_table(
            "energyprofile",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("height_cm", sa.Float(), nullable=True),
            sa.Column("weight_kg", sa.Float(), nullable=True),
            sa.Column("birth_year", sa.Integer(), nullable=True),
            sa.Column("body", sa.String(), nullable=False, server_default=""),
            sa.Column("activity", sa.String(), nullable=False, server_default="light"),
            sa.Column("override_kj", sa.Integer(), nullable=True),
            sa.Column("evening_check", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )
    if "food" not in tables:
        op.create_table(
            "food",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.String(), nullable=False),
            sa.Column("brand", sa.String(), nullable=False, server_default=""),
            sa.Column("code", sa.String(), nullable=False, server_default=""),
            sa.Column("kj_100g", sa.Float(), nullable=False, server_default="0"),
            sa.Column("protein_100g", sa.Float(), nullable=False, server_default="0"),
            sa.Column("carbs_100g", sa.Float(), nullable=False, server_default="0"),
            sa.Column("fat_100g", sa.Float(), nullable=False, server_default="0"),
            sa.Column("serving_g", sa.Float(), nullable=True),
            sa.Column("serving_label", sa.String(), nullable=False, server_default=""),
            sa.Column("favourite", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("last_used_at", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("source", sa.String(), nullable=False, server_default="own"),
            *_placed(),
        )
        op.create_index("ix_food_name", "food", ["name"])
        op.create_index("ix_food_code", "food", ["code"])
        op.create_index("ix_food_room", "food", ["room"])
    if "recipe" not in tables:
        op.create_table(
            "recipe",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.String(), nullable=False),
            sa.Column("items", sa.String(), nullable=False, server_default="[]"),
            sa.Column("serves", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("method", sa.String(), nullable=False, server_default=""),
            sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("source", sa.String(), nullable=False, server_default="phone"),
            *_placed(),
        )
        op.create_index("ix_recipe_room", "recipe", ["room"])
    if "meallog" not in tables:
        op.create_table(
            "meallog",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("day", sa.Date(), nullable=False),
            sa.Column("meal", sa.String(), nullable=False, server_default="snack"),
            sa.Column("name", sa.String(), nullable=False, server_default=""),
            sa.Column("food_id", sa.Integer(), sa.ForeignKey("food.id"), nullable=True),
            sa.Column("recipe_id", sa.Integer(), sa.ForeignKey("recipe.id"), nullable=True),
            sa.Column("grams", sa.Float(), nullable=True),
            sa.Column("kj", sa.Float(), nullable=False, server_default="0"),
            sa.Column("protein_g", sa.Float(), nullable=False, server_default="0"),
            sa.Column("carbs_g", sa.Float(), nullable=False, server_default="0"),
            sa.Column("fat_g", sa.Float(), nullable=False, server_default="0"),
            sa.Column("status", sa.String(), nullable=False, server_default="logged"),
            sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("client_id", sa.String(), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("source", sa.String(), nullable=False, server_default="phone"),
            *_placed(),
        )
        op.create_index("ix_meallog_day", "meallog", ["day"])
        op.create_index("ix_meallog_client_id", "meallog", ["client_id"])
        op.create_index("ix_meallog_room", "meallog", ["room"])


def downgrade() -> None:
    pass  # nothing is dropped
