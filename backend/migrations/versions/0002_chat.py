"""Add per-member chat threads and approval records."""
from alembic import op
import sqlalchemy as sa

revision = "0002_chat"
down_revision = "0001_phase1_models"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "chatthread",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("member_id", sa.Integer(), sa.ForeignKey("crewmember.id"), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_chatthread_member_id", "chatthread", ["member_id"])
    op.create_table(
        "chatmessage",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("thread_id", sa.Integer(), sa.ForeignKey("chatthread.id"), nullable=False),
        sa.Column("role", sa.String(), nullable=False),
        sa.Column("content", sa.String(), nullable=False),
        sa.Column("provider", sa.String(), nullable=False),
        sa.Column("model_name", sa.String(), nullable=False),
        sa.Column("approval_action", sa.String(), nullable=False),
        sa.Column("approval_status", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_chatmessage_thread_id", "chatmessage", ["thread_id"])
    op.create_index("ix_chatmessage_role", "chatmessage", ["role"])


def downgrade():
    op.drop_index("ix_chatmessage_role", table_name="chatmessage")
    op.drop_index("ix_chatmessage_thread_id", table_name="chatmessage")
    op.drop_table("chatmessage")
    op.drop_index("ix_chatthread_member_id", table_name="chatthread")
    op.drop_table("chatthread")
