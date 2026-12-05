"""Phase 2 slice C: the phone's id for a past credit added offline, so a resend is saved once.

Additive only. The server's startup (db.add_missing_columns) may already have added it, so the step checks first.
"""
from alembic import op
import sqlalchemy as sa


revision = "0025_credit_client_id"
down_revision = "0024_contact_client_id"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "credit" in set(inspector.get_table_names()) and "client_id" not in {column["name"] for column in inspector.get_columns("credit")}:
        op.add_column("credit", sa.Column("client_id", sa.String(), nullable=False, server_default=""))
        op.create_index("ix_credit_client_id", "credit", ["client_id"])


def downgrade() -> None:
    # Additive only: never drop Marcus's data.
    pass
