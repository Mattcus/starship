"""Add explicit finish-line metadata to projects."""
from alembic import op
import sqlalchemy as sa

revision = "0013_execution_direction"
down_revision = "0012_opportunity_feedback"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    project_columns = {column["name"] for column in inspector.get_columns("project")}
    if "deadline_status" not in project_columns:
        op.add_column("project", sa.Column("deadline_status", sa.String(), nullable=False, server_default="unknown"))
    if "scope_status" not in project_columns:
        op.add_column("project", sa.Column("scope_status", sa.String(), nullable=False, server_default="unknown"))
    tables = set(inspector.get_table_names())
    if "financialprofile" not in tables:
        op.create_table(
            "financialprofile",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("current_monthly_income", sa.Float(), nullable=True),
            sa.Column("creative_monthly_income", sa.Float(), nullable=True),
            sa.Column("monthly_expenses", sa.Float(), nullable=True),
            sa.Column("replacement_income_target", sa.Float(), nullable=True),
            sa.Column("desired_employment_fraction", sa.Float(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )
    if "calendarsyncstatus" not in tables:
        op.create_table(
            "calendarsyncstatus",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("synced_at", sa.DateTime(), nullable=False),
            sa.Column("calendar_name", sa.String(), nullable=False, server_default=""),
            sa.Column("event_count", sa.Integer(), nullable=False, server_default="0"),
        )


def downgrade() -> None:
    op.drop_table("financialprofile")
    op.drop_table("calendarsyncstatus")
    op.drop_column("project", "scope_status")
    op.drop_column("project", "deadline_status")
