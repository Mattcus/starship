"""Store the source calendar colour with synced events."""
from alembic import op
import sqlalchemy as sa

revision = "0008_calendar_colours"
down_revision = "0007_calendar"
branch_labels = None
depends_on = None


def upgrade():
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("calendarevent")}
    if "calendar_color" not in columns:
        op.add_column("calendarevent", sa.Column("calendar_color", sa.String(), nullable=False, server_default=""))


def downgrade():
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("calendarevent")}
    if "calendar_color" in columns:
        op.drop_column("calendarevent", "calendar_color")
