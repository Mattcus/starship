"""Record which crew role assessed an opportunity."""
from alembic import op
import sqlalchemy as sa

revision = "0014_opportunity_recommender"
down_revision = "0013_execution_direction"
branch_labels = None
depends_on = None


def upgrade() -> None:
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("opportunity")}
    if "recommended_by" not in columns:
        op.add_column("opportunity", sa.Column("recommended_by", sa.String(), nullable=False, server_default=""))


def downgrade() -> None:
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("opportunity")}
    if "recommended_by" in columns:
        op.drop_column("opportunity", "recommended_by")
