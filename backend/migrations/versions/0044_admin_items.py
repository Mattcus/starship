"""Phase 5 slice A: life admin in the Quarters (renewals, appointments, enrolments, documents).

Additive only. The server's startup (create_all) may already have made the table, so it checks first.
"""
from alembic import op
import sqlalchemy as sa


revision = "0044_admin_items"
down_revision = "0043_gym_places"
branch_labels = None
depends_on = None


def upgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "adminitem" not in tables:
        op.create_table(
            "adminitem",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("client_id", sa.String(), nullable=False, server_default=""),
            sa.Column("kind", sa.String(), nullable=False, server_default="renewal"),
            sa.Column("title", sa.String(), nullable=False, server_default=""),
            sa.Column("person", sa.String(), nullable=False, server_default=""),
            sa.Column("due", sa.Date(), nullable=True),
            sa.Column("due_time", sa.String(), nullable=False, server_default=""),
            sa.Column("warn_days", sa.Integer(), nullable=False, server_default="14"),
            sa.Column("repeat_months", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("place", sa.String(), nullable=False, server_default=""),
            sa.Column("kept_at", sa.String(), nullable=False, server_default=""),
            sa.Column("cost_cents", sa.Integer(), nullable=True),
            sa.Column("notes", sa.String(), nullable=False, server_default=""),
            sa.Column("status", sa.String(), nullable=False, server_default="open"),
            sa.Column("done_on", sa.Date(), nullable=True),
            sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("source", sa.String(), nullable=False, server_default="phone"),
            sa.Column("room", sa.String(), nullable=False, server_default=""),
            sa.Column("track", sa.String(), nullable=False, server_default="life"),
            sa.Column("owner", sa.String(), nullable=False, server_default="marcus"),
            sa.Column("sharing", sa.String(), nullable=False, server_default="private"),
            sa.Column("tags", sa.String(), nullable=False, server_default=""),
        )
        for column in ("client_id", "kind", "due", "status", "room"):
            op.create_index(f"ix_adminitem_{column}", "adminitem", [column])


def downgrade() -> None:
    pass  # nothing is ever dropped
