"""Sunday planning: one row per week with its focus goals, how last week felt, and when it was locked in

Additive only. The server's startup (create_all) may already have made it, so it checks first.
"""
from alembic import op
import sqlalchemy as sa


revision = "0054_week_plan"
down_revision = "0053_suggestion_mutes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "weekplan" in set(sa.inspect(op.get_bind()).get_table_names()):
        return
    op.create_table(
        "weekplan",
        sa.Column("week_start", sa.Date(), primary_key=True),
        sa.Column("focus_goal_ids", sa.String(), nullable=False, server_default="[]"),
        sa.Column("energy", sa.Integer(), nullable=True),
        sa.Column("locked_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("tags", sa.String(), nullable=False, server_default=""),
        sa.Column("source", sa.String(), nullable=False, server_default="phone"),
        sa.Column("room", sa.String(), nullable=False, server_default=""),
        sa.Column("track", sa.String(), nullable=False, server_default="life"),
        sa.Column("owner", sa.String(), nullable=False, server_default="marcus"),
        sa.Column("sharing", sa.String(), nullable=False, server_default="private"),
    )
    op.create_index("ix_weekplan_room", "weekplan", ["room"])


def downgrade() -> None:
    pass  # additive: nothing is ever dropped
