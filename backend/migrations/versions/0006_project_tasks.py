"""Add structured tasks linked to projects."""
from alembic import op
import sqlalchemy as sa

revision = "0006_project_tasks"
down_revision = "0005_phase3"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "projecttask",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("project.id"), nullable=False),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("description", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("estimate_minutes", sa.Integer(), nullable=True),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("source", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_projecttask_project_id", "projecttask", ["project_id"])
    op.create_index("ix_projecttask_status", "projecttask", ["status"])


def downgrade():
    op.drop_index("ix_projecttask_status", table_name="projecttask")
    op.drop_index("ix_projecttask_project_id", table_name="projecttask")
    op.drop_table("projecttask")
