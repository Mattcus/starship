"""Quarters: his wife (date night and break day rhythms, activity ideas)

Additive only. The server's startup (create_all) may already have made the tables, so it checks first.
"""
from alembic import op
import sqlalchemy as sa


revision = "0047_partner"
down_revision = "0046_people"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    person_columns = {column["name"] for column in inspector.get_columns("person")} if "person" in tables else set()
    for name in ("datenight_days", "break_days"):
        if "person" in tables and name not in person_columns:
            op.add_column("person", sa.Column(name, sa.Integer(), nullable=False, server_default="0"))
    if "activityidea" not in tables:
        op.create_table(
            "activityidea",
            sa.Column("room", sa.String(), nullable=False, server_default=""),
            sa.Column("track", sa.String(), nullable=False, server_default="life"),
            sa.Column("owner", sa.String(), nullable=False, server_default="marcus"),
            sa.Column("sharing", sa.String(), nullable=False, server_default="private"),
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("client_id", sa.String(), nullable=False, server_default=""),
            sa.Column("for_whom", sa.String(), nullable=False, server_default="date"),
            sa.Column("text", sa.String(), nullable=False, server_default=""),
            sa.Column("setting", sa.String(), nullable=False, server_default="either"),
            sa.Column("cost", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("notes", sa.String(), nullable=False, server_default=""),
            sa.Column("last_used", sa.Date(), nullable=True),
            sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("tags", sa.String(), nullable=False, server_default=""),
            sa.Column("source", sa.String(), nullable=False, server_default="phone"),
        )
        op.create_index("ix_activityidea_room", "activityidea", ["room"])
        op.create_index("ix_activityidea_client_id", "activityidea", ["client_id"])
        op.create_index("ix_activityidea_for_whom", "activityidea", ["for_whom"])


def downgrade() -> None:
    pass  # nothing is ever dropped
