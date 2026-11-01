"""Add cached calendar events and approval-gated work blocks."""
from alembic import op
import sqlalchemy as sa

revision = "0007_calendar"
down_revision = "0006_project_tasks"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "calendarevent",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("external_key", sa.String(), nullable=False, unique=True),
        sa.Column("uid", sa.String(), nullable=False),
        sa.Column("calendar_url", sa.String(), nullable=False),
        sa.Column("calendar_name", sa.String(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=False),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("all_day", sa.Boolean(), nullable=False),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=False),
    )
    for column in ("external_key", "uid", "start_at"):
        op.create_index(f"ix_calendarevent_{column}", "calendarevent", [column], unique=column == "external_key")
    op.create_table(
        "proposedblock",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("project.id"), nullable=True),
        sa.Column("task_id", sa.Integer(), nullable=True),
        sa.Column("reason", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("created_by", sa.String(), nullable=False),
        sa.Column("external_uid", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    for column in ("start_at", "project_id", "status"):
        op.create_index(f"ix_proposedblock_{column}", "proposedblock", [column])


def downgrade():
    for column in ("status", "project_id", "start_at"):
        op.drop_index(f"ix_proposedblock_{column}", table_name="proposedblock")
    op.drop_table("proposedblock")
    for column in ("start_at", "uid", "external_key"):
        op.drop_index(f"ix_calendarevent_{column}", table_name="calendarevent")
    op.drop_table("calendarevent")
