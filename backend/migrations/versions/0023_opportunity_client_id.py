"""Phase 2 slice A: the phone's id for an opportunity Marcus adds offline, so a resent add is saved once.

Additive only. The server's startup (db.add_missing_columns) may already have added it, so the step checks first.
"""
from alembic import op
import sqlalchemy as sa


revision = "0023_opportunity_client_id"
down_revision = "0022_habits_routines"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "opportunity" in set(inspector.get_table_names()) and "client_id" not in {column["name"] for column in inspector.get_columns("opportunity")}:
        op.add_column("opportunity", sa.Column("client_id", sa.String(), nullable=False, server_default=""))
        op.create_index("ix_opportunity_client_id", "opportunity", ["client_id"])


def downgrade() -> None:
    # Additive only: never drop Marcus's data.
    pass
