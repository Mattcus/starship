"""Create the initial project and crew tables."""
from alembic import op
import sqlalchemy as sa

revision = "0001_phase1_models"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("project", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("title", sa.String(length=160), nullable=False), sa.Column("description", sa.String(), nullable=False), sa.Column("type", sa.String(), nullable=False), sa.Column("category", sa.String(), nullable=False), sa.Column("status", sa.String(), nullable=False), sa.Column("progress", sa.Integer(), nullable=False), sa.Column("deadline", sa.Date(), nullable=True), sa.Column("cadence", sa.String(), nullable=False), sa.Column("priority", sa.String(), nullable=False), sa.Column("tags", sa.String(), nullable=False), sa.Column("notes", sa.String(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_project_title", "project", ["title"])
    op.create_index("ix_project_status", "project", ["status"])
    op.create_table("crewmember", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("name", sa.String(length=100), nullable=False), sa.Column("role", sa.String(), nullable=False), sa.Column("personality", sa.String(), nullable=False), sa.Column("description", sa.String(), nullable=False), sa.Column("avatar", sa.String(), nullable=False), sa.Column("backend", sa.String(), nullable=False), sa.Column("model_name", sa.String(), nullable=False), sa.Column("active", sa.Boolean(), nullable=False), sa.Column("check_in_style", sa.String(), nullable=False), sa.Column("check_in_frequency", sa.String(), nullable=False), sa.Column("quiet_hours", sa.String(), nullable=False), sa.Column("permissions", sa.String(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_crewmember_name", "crewmember", ["name"])

def downgrade():
    op.drop_index("ix_crewmember_name", table_name="crewmember")
    op.drop_table("crewmember")
    op.drop_index("ix_project_status", table_name="project")
    op.drop_index("ix_project_title", table_name="project")
    op.drop_table("project")
