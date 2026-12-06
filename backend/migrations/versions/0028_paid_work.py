"""Phase 2 slice G: paid hours, commissions and freedom milestones.

Additive only: one new table (worklog) and new nullable or defaulted columns. The server's startup (create_all and
db.add_missing_columns) may already have made them, so each step checks first.
"""
from alembic import op
import sqlalchemy as sa


revision = "0028_paid_work"
down_revision = "0027_vault"
branch_labels = None
depends_on = None


def _columns(inspector, table: str) -> set[str]:
    return {column["name"] for column in inspector.get_columns(table)}


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "worklog" not in set(inspector.get_table_names()):
        op.create_table(
            "worklog",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("project_id", sa.Integer(), sa.ForeignKey("project.id"), nullable=False),
            sa.Column("task_id", sa.Integer(), sa.ForeignKey("projecttask.id"), nullable=True),
            sa.Column("started_at", sa.DateTime(), nullable=True),
            sa.Column("ended_at", sa.DateTime(), nullable=True),
            sa.Column("minutes", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("worked_on", sa.Date(), nullable=False),
            sa.Column("rate_cents", sa.Integer(), nullable=True),
            sa.Column("note", sa.String(), nullable=False, server_default=""),
            sa.Column("invoice_id", sa.Integer(), sa.ForeignKey("invoice.id"), nullable=True),
            sa.Column("client_id", sa.String(), nullable=False, server_default=""),
            sa.Column("room", sa.String(), nullable=False, server_default=""),
            sa.Column("track", sa.String(), nullable=False, server_default="life"),
            sa.Column("owner", sa.String(), nullable=False, server_default="marcus"),
            sa.Column("sharing", sa.String(), nullable=False, server_default="private"),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("tags", sa.String(), nullable=False, server_default=""),
            sa.Column("source", sa.String(), nullable=False, server_default="phone"),
        )
        for column in ("project_id", "task_id", "worked_on", "invoice_id", "client_id", "room"):
            op.create_index(f"ix_worklog_{column}", "worklog", [column])
    for table in ("project", "projecttask"):
        present = _columns(inspector, table)
        if "paid_kind" not in present:
            op.add_column(table, sa.Column("paid_kind", sa.String(), nullable=False, server_default=""))
        for column in ("rate_cents", "fee_cents", "stream_id"):
            if column not in present:
                op.add_column(table, sa.Column(column, sa.Integer(), nullable=True))
    if "kind" not in _columns(inspector, "invoice"):
        op.add_column("invoice", sa.Column("kind", sa.String(), nullable=False, server_default=""))
    present = _columns(inspector, "financialprofile")
    if "savings_cents" not in present:
        op.add_column("financialprofile", sa.Column("savings_cents", sa.Integer(), nullable=True))
    if "freedom_hits" not in present:
        op.add_column("financialprofile", sa.Column("freedom_hits", sa.String(), nullable=False, server_default=""))


def downgrade() -> None:
    # Additive only: never drop Marcus's data.
    pass
