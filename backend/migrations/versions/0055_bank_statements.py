"""Bank statements in the Vault: imported transactions, the categorising rules he teaches, and each import

Additive only. The server's startup (create_all) may already have made them, so it checks first.
"""
from alembic import op
import sqlalchemy as sa


revision = "0055_bank_statements"
down_revision = "0054_week_plan"
branch_labels = None
depends_on = None


def _placed() -> list[sa.Column]:
    return [
        sa.Column("tags", sa.String(), nullable=False, server_default=""),
        sa.Column("room", sa.String(), nullable=False, server_default=""),
        sa.Column("track", sa.String(), nullable=False, server_default="life"),
        sa.Column("owner", sa.String(), nullable=False, server_default="marcus"),
        sa.Column("sharing", sa.String(), nullable=False, server_default="private"),
    ]


def upgrade() -> None:
    have = set(sa.inspect(op.get_bind()).get_table_names())
    if "banktransaction" not in have:
        op.create_table(
            "banktransaction",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("posted_on", sa.Date(), nullable=False),
            sa.Column("amount_cents", sa.Integer(), nullable=False),
            sa.Column("description", sa.String(300), nullable=False, server_default=""),
            sa.Column("merchant", sa.String(120), nullable=False, server_default=""),
            sa.Column("category", sa.String(40), nullable=False, server_default="Other"),
            sa.Column("category_by", sa.String(), nullable=False, server_default="rule"),
            sa.Column("account", sa.String(80), nullable=False, server_default=""),
            sa.Column("fingerprint", sa.String(), nullable=False, unique=True),
            sa.Column("import_id", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("source", sa.String(), nullable=False, server_default="csv"),
            *_placed(),
        )
        for column in ("posted_on", "merchant", "category", "fingerprint", "import_id", "room"):
            op.create_index(f"ix_banktransaction_{column}", "banktransaction", [column], unique=column == "fingerprint")
    if "spendrule" not in have:
        op.create_table(
            "spendrule",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("merchant", sa.String(120), nullable=False, unique=True),
            sa.Column("category", sa.String(40), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("source", sa.String(), nullable=False, server_default="phone"),
            *_placed(),
        )
        op.create_index("ix_spendrule_merchant", "spendrule", ["merchant"], unique=True)
        op.create_index("ix_spendrule_room", "spendrule", ["room"])
    if "bankimport" not in have:
        op.create_table(
            "bankimport",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("file_name", sa.String(200), nullable=False, server_default=""),
            sa.Column("layout", sa.String(60), nullable=False, server_default=""),
            sa.Column("account", sa.String(80), nullable=False, server_default=""),
            sa.Column("added", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("skipped", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("first_on", sa.Date(), nullable=True),
            sa.Column("last_on", sa.Date(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("source", sa.String(), nullable=False, server_default="phone"),
            *_placed(),
        )
        op.create_index("ix_bankimport_room", "bankimport", ["room"])


def downgrade() -> None:
    pass  # additive: nothing is ever dropped
