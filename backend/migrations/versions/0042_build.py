"""Phase 4 slice G: tape measurements and weigh-ins for the build tracker.

Additive only. The server's startup (create_all) may already have made the table, so it checks first.
"""
from alembic import op
import sqlalchemy as sa


revision = "0042_build"
down_revision = "0041_gym"
branch_labels = None
depends_on = None


def upgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "bodymeasure" not in tables:
        op.create_table(
            "bodymeasure",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("day", sa.Date(), nullable=False),
            sa.Column("kind", sa.String(), nullable=False),
            sa.Column("value", sa.Float(), nullable=False, server_default="0"),
            sa.Column("note", sa.String(), nullable=False, server_default=""),
            sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("client_id", sa.String(), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("source", sa.String(), nullable=False, server_default="phone"),
            sa.Column("room", sa.String(), nullable=False, server_default=""),
            sa.Column("track", sa.String(), nullable=False, server_default="life"),
            sa.Column("owner", sa.String(), nullable=False, server_default="marcus"),
            sa.Column("sharing", sa.String(), nullable=False, server_default="private"),
            sa.Column("tags", sa.String(), nullable=False, server_default=""),
        )
        op.create_index("ix_bodymeasure_day", "bodymeasure", ["day"])
        op.create_index("ix_bodymeasure_kind", "bodymeasure", ["kind"])
        op.create_index("ix_bodymeasure_client_id", "bodymeasure", ["client_id"])
        op.create_index("ix_bodymeasure_room", "bodymeasure", ["room"])


def downgrade() -> None:
    pass  # nothing is ever dropped
