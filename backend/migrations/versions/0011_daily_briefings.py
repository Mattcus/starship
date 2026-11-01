"""Save generated daily briefings for the home page and archive."""
from alembic import op
import sqlalchemy as sa

revision = "0011_daily_briefings"
down_revision = "0010_opportunity_intelligence"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "dailybriefing",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("date_key", sa.String(), nullable=False, unique=True),
        sa.Column("timezone", sa.String(), nullable=False, server_default="Australia/Melbourne"),
        sa.Column("content", sa.String(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_dailybriefing_date_key", "dailybriefing", ["date_key"], unique=True)


def downgrade():
    op.drop_index("ix_dailybriefing_date_key", table_name="dailybriefing")
    op.drop_table("dailybriefing")
