"""Phase 1 slice F: habits (repeating ticks with a streak) and routines (a timed list of steps).

Additive only: four new tables. The server's startup (create_all) may already have made them, so each step checks first.
"""
from alembic import op
import sqlalchemy as sa


revision = "0022_habits_routines"
down_revision = "0021_mission_order"
branch_labels = None
depends_on = None


def _placed() -> list[sa.Column]:
    return [
        sa.Column("room", sa.String(), nullable=False, server_default=""),
        sa.Column("track", sa.String(), nullable=False, server_default="life"),
        sa.Column("owner", sa.String(), nullable=False, server_default="marcus"),
        sa.Column("sharing", sa.String(), nullable=False, server_default="private"),
        sa.Column("tags", sa.String(), nullable=False, server_default=""),
        sa.Column("source", sa.String(), nullable=False, server_default="phone"),
    ]


def _repeating(extra: list[sa.Column]) -> list[sa.Column]:
    return [
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("cadence", sa.String(), nullable=False, server_default="daily"),
        *extra,
        sa.Column("streak", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("best_streak", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_done_on", sa.Date(), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("client_id", sa.String(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        *_placed(),
    ]


def upgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "habit" not in tables:
        op.create_table("habit", *_repeating([sa.Column("time_segment", sa.String(), nullable=False, server_default="any")]))
    if "habitcheck" not in tables:
        op.create_table(
            "habitcheck",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("habit_id", sa.Integer(), sa.ForeignKey("habit.id"), nullable=False, index=True),
            sa.Column("done_on", sa.Date(), nullable=False, index=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
    if "routine" not in tables:
        op.create_table("routine", *_repeating([
            sa.Column("time_segment", sa.String(), nullable=False, server_default="morning"),
            sa.Column("steps", sa.String(), nullable=False, server_default="[]"),
        ]))
    if "routinerun" not in tables:
        op.create_table(
            "routinerun",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("routine_id", sa.Integer(), sa.ForeignKey("routine.id"), nullable=False, index=True),
            sa.Column("done_on", sa.Date(), nullable=False, index=True),
            sa.Column("minutes", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )


def downgrade() -> None:
    # Additive only: never drop Marcus's data.
    pass
