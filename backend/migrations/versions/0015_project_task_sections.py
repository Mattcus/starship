"""Group project tasks into named sections."""
from alembic import op
import sqlalchemy as sa


revision = "0015_project_task_sections"
down_revision = "0014_opportunity_recommender"
branch_labels = None
depends_on = None


def upgrade() -> None:
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("projecttask")}
    if "section" not in columns:
        op.add_column("projecttask", sa.Column("section", sa.String(), nullable=False, server_default=""))


def downgrade() -> None:
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("projecttask")}
    if "section" in columns:
        op.drop_column("projecttask", "section")
