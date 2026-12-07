"""Why am I seeing this: the day type on suggestion answers, and quietened kinds of suggestion

Additive only. The server's startup (create_all, add_missing_columns) may already have made them, so it checks first.
"""
from alembic import op
import sqlalchemy as sa


revision = "0053_suggestion_mutes"
down_revision = "0052_rewards"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    if "suggestionfeedback" in tables and "day_type" not in {c["name"] for c in inspector.get_columns("suggestionfeedback")}:
        op.add_column("suggestionfeedback", sa.Column("day_type", sa.String(), nullable=False, server_default=""))
    if "suggestionmute" not in tables:
        op.create_table(
            "suggestionmute",
            sa.Column("key", sa.String(), primary_key=True),
            sa.Column("kind", sa.String(), nullable=False, server_default=""),
            sa.Column("day_type", sa.String(), nullable=False, server_default=""),
            sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_suggestionmute_kind", "suggestionmute", ["kind"])


def downgrade() -> None:
    pass  # additive: nothing is ever dropped
