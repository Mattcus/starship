"""Phase 4 slice F: the Gym's training plan, workouts and sets.

Additive only. The server's startup (create_all) may already have made the tables, so it checks first.
"""
from alembic import op
import sqlalchemy as sa


revision = "0041_gym"
down_revision = "0040_kitchen_plans"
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
    if "trainingplan" not in tables:
        op.create_table(
            "trainingplan",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.String(), nullable=False, server_default=""),
            sa.Column("goal", sa.String(), nullable=False, server_default=""),
            sa.Column("days_per_week", sa.Integer(), nullable=False, server_default="3"),
            sa.Column("place", sa.String(), nullable=False, server_default="gym"),
            sa.Column("equipment", sa.String(), nullable=False, server_default="[]"),
            sa.Column("injuries", sa.String(), nullable=False, server_default=""),
            sa.Column("days", sa.String(), nullable=False, server_default="[]"),
            sa.Column("status", sa.String(), nullable=False, server_default="active"),
            sa.Column("written_by", sa.String(), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("source", sa.String(), nullable=False, server_default="phone"),
            *_placed(),
        )
        op.create_index("ix_trainingplan_status", "trainingplan", ["status"])
        op.create_index("ix_trainingplan_room", "trainingplan", ["room"])
    if "workout" not in tables:
        op.create_table(
            "workout",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("day", sa.Date(), nullable=False),
            sa.Column("plan_id", sa.Integer(), sa.ForeignKey("trainingplan.id"), nullable=True),
            sa.Column("day_key", sa.String(), nullable=False, server_default=""),
            sa.Column("name", sa.String(), nullable=False, server_default=""),
            sa.Column("kind", sa.String(), nullable=False, server_default="strength"),
            sa.Column("status", sa.String(), nullable=False, server_default="done"),
            sa.Column("shortened", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("started_at", sa.DateTime(), nullable=True),
            sa.Column("finished_at", sa.DateTime(), nullable=True),
            sa.Column("minutes", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("kj", sa.Float(), nullable=False, server_default="0"),
            sa.Column("note", sa.String(), nullable=False, server_default=""),
            sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("client_id", sa.String(), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("source", sa.String(), nullable=False, server_default="phone"),
            *_placed(),
        )
        op.create_index("ix_workout_day", "workout", ["day"])
        op.create_index("ix_workout_client_id", "workout", ["client_id"])
        op.create_index("ix_workout_room", "workout", ["room"])
    if "workoutset" not in tables:
        op.create_table(
            "workoutset",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("workout_id", sa.Integer(), sa.ForeignKey("workout.id"), nullable=False),
            sa.Column("exercise", sa.String(), nullable=False),
            sa.Column("set_no", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("target_reps", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("reps", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("weight_kg", sa.Float(), nullable=False, server_default="0"),
            sa.Column("done", sa.Boolean(), nullable=False, server_default=sa.false()),
        )
        op.create_index("ix_workoutset_workout_id", "workoutset", ["workout_id"])
        op.create_index("ix_workoutset_exercise", "workoutset", ["exercise"])


def downgrade() -> None:
    pass  # nothing is dropped
