"""Quarters: kids (school details on a person, milestones)

Additive only. The server's startup (create_all) may already have made the tables, so it checks first.
"""
from alembic import op
import sqlalchemy as sa


revision = "0048_kids"
down_revision = "0047_partner"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    person_columns = {column["name"] for column in inspector.get_columns("person")} if "person" in tables else set()
    for name in ("school", "school_info"):
        if "person" in tables and name not in person_columns:
            op.add_column("person", sa.Column(name, sa.String(), nullable=False, server_default=""))
    if "milestone" not in tables:
        op.create_table(
            "milestone",
            sa.Column("room", sa.String(), nullable=False, server_default=""),
            sa.Column("track", sa.String(), nullable=False, server_default="life"),
            sa.Column("owner", sa.String(), nullable=False, server_default="marcus"),
            sa.Column("sharing", sa.String(), nullable=False, server_default="private"),
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("client_id", sa.String(), nullable=False, server_default=""),
            sa.Column("person_id", sa.Integer(), nullable=False),
            sa.Column("title", sa.String(), nullable=False, server_default=""),
            sa.Column("on", sa.Date(), nullable=True),
            sa.Column("notes", sa.String(), nullable=False, server_default=""),
            sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("tags", sa.String(), nullable=False, server_default=""),
            sa.Column("source", sa.String(), nullable=False, server_default="phone"),
        )
        op.create_index("ix_milestone_room", "milestone", ["room"])
        op.create_index("ix_milestone_client_id", "milestone", ["client_id"])
        op.create_index("ix_milestone_person_id", "milestone", ["person_id"])


def downgrade() -> None:
    pass  # nothing is ever dropped
