"""Store whether an opportunity recommendation was useful."""
from alembic import op
import sqlalchemy as sa

revision = "0012_opportunity_feedback"
down_revision = "0011_daily_briefings"
branch_labels = None
depends_on = None


def upgrade():
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("opportunity")}
    if "recommendation_feedback" not in columns:
        op.add_column("opportunity", sa.Column("recommendation_feedback", sa.String(), nullable=False, server_default=""))


def downgrade():
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("opportunity")}
    if "recommendation_feedback" in columns:
        op.drop_column("opportunity", "recommendation_feedback")
