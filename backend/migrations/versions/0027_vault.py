"""Phase 2 slice F: the Vault. Income streams, and which stream each payment and invoice belongs to.

Additive only: one new table and new nullable or defaulted columns. The server's startup (create_all and
db.add_missing_columns) may already have made them, so each step checks first.
"""
from alembic import op
import sqlalchemy as sa


revision = "0027_vault"
down_revision = "0026_comms"
branch_labels = None
depends_on = None


def _columns(inspector, table: str) -> set[str]:
    return {column["name"] for column in inspector.get_columns(table)}


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    if "incomestream" not in tables:
        op.create_table(
            "incomestream",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.String(), nullable=False),
            sa.Column("kind", sa.String(), nullable=False, server_default="other"),
            sa.Column("expected_monthly_cents", sa.Integer(), nullable=True),
            sa.Column("rate_cents", sa.Integer(), nullable=True),
            sa.Column("project_id", sa.Integer(), sa.ForeignKey("project.id"), nullable=True),
            sa.Column("note", sa.String(), nullable=False, server_default=""),
            sa.Column("status", sa.String(), nullable=False, server_default="active"),
            sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("room", sa.String(), nullable=False, server_default=""),
            sa.Column("track", sa.String(), nullable=False, server_default="life"),
            sa.Column("owner", sa.String(), nullable=False, server_default="marcus"),
            sa.Column("sharing", sa.String(), nullable=False, server_default="private"),
            sa.Column("client_id", sa.String(), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("tags", sa.String(), nullable=False, server_default=""),
            sa.Column("source", sa.String(), nullable=False, server_default="phone"),
        )
        for column in ("status", "client_id", "room"):
            op.create_index(f"ix_incomestream_{column}", "incomestream", [column])
    for table in ("receivedincome", "invoice"):
        present = _columns(inspector, table)
        if "stream_id" not in present:
            op.add_column(table, sa.Column("stream_id", sa.Integer(), nullable=True))
            op.create_index(f"ix_{table}_stream_id", table, ["stream_id"])
        if "client_id" not in present:
            op.add_column(table, sa.Column("client_id", sa.String(), nullable=False, server_default=""))
            op.create_index(f"ix_{table}_client_id", table, ["client_id"])
    if "chased_on" not in _columns(inspector, "invoice"):
        op.add_column("invoice", sa.Column("chased_on", sa.Date(), nullable=True))
    if "tax_set_aside_percent" not in _columns(inspector, "financialprofile"):
        op.add_column("financialprofile", sa.Column("tax_set_aside_percent", sa.Float(), nullable=True))


def downgrade() -> None:
    # Additive only: never drop Marcus's data.
    pass
