"""Add persistent team chat."""
from alembic import op
import sqlalchemy as sa

revision = "0004_team_chat"
down_revision = "0003_memories"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "teamchatmessage",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("role", sa.String(), nullable=False),
        sa.Column("speaker", sa.String(), nullable=False),
        sa.Column("content", sa.String(), nullable=False),
        sa.Column("provider", sa.String(), nullable=False),
        sa.Column("model_name", sa.String(), nullable=False),
        sa.Column("approval_action", sa.String(), nullable=False),
        sa.Column("approval_status", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_teamchatmessage_role", "teamchatmessage", ["role"])


def downgrade():
    op.drop_index("ix_teamchatmessage_role", table_name="teamchatmessage")
    op.drop_table("teamchatmessage")
