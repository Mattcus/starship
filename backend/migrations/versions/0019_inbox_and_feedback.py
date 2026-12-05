"""Phase 1 slice B: the quick-capture inbox and suggestion feedback.

Additive only: two new tables. The server's startup (create_all) makes them too, so each step checks first.
"""
from alembic import op
import sqlalchemy as sa


revision = "0019_inbox_and_feedback"
down_revision = "0018_day_overrides"
branch_labels = None
depends_on = None


def upgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "inboxitem" not in tables:
        op.create_table(
            "inboxitem",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("text", sa.String(), nullable=False),
            sa.Column("status", sa.String(), nullable=False, server_default="open"),
            sa.Column("project_id", sa.Integer(), sa.ForeignKey("project.id"), nullable=True),
            sa.Column("task_id", sa.Integer(), sa.ForeignKey("projecttask.id"), nullable=True),
            sa.Column("client_id", sa.String(), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("room", sa.String(), nullable=False, server_default=""),
            sa.Column("track", sa.String(), nullable=False, server_default="life"),
            sa.Column("tags", sa.String(), nullable=False, server_default=""),
            sa.Column("source", sa.String(), nullable=False, server_default="capture"),
            sa.Column("owner", sa.String(), nullable=False, server_default="marcus"),
            sa.Column("sharing", sa.String(), nullable=False, server_default="private"),
        )
    if "suggestionfeedback" not in tables:
        op.create_table(
            "suggestionfeedback",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("key", sa.String(), nullable=False),
            sa.Column("kind", sa.String(), nullable=False),
            sa.Column("response", sa.String(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )


def downgrade() -> None:
    # Additive only: never drop Marcus's data.
    pass
