"""Phase 4 slice C: daily Apple Health totals (one row per day per kind).

Additive only. The server's startup (create_all) may already have made the table, so it checks first.
"""
from alembic import op
import sqlalchemy as sa


revision = "0038_health_days"
down_revision = "0037_captains_log"
branch_labels = None
depends_on = None


def upgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "healthday" not in tables:
        op.create_table(
            "healthday",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("day", sa.Date(), nullable=False),
            sa.Column("kind", sa.String(), nullable=False),
            sa.Column("value", sa.Float(), nullable=False, server_default="0"),
            sa.Column("source", sa.String(), nullable=False, server_default="health"),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_healthday_day", "healthday", ["day"])
        op.create_index("ix_healthday_kind", "healthday", ["kind"])


def downgrade() -> None:
    pass  # nothing is dropped
