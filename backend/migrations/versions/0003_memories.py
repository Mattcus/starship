"""Add durable memory storage."""
from alembic import op
import sqlalchemy as sa

revision = "0003_memories"
down_revision = "0002_chat"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "memory",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("category", sa.String(), nullable=False),
        sa.Column("content", sa.String(), nullable=False),
        sa.Column("importance", sa.Integer(), nullable=False),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("project.id"), nullable=True),
        sa.Column("source_key", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_memory_category", "memory", ["category"])
    op.create_index("ix_memory_project_id", "memory", ["project_id"])
    op.create_index("ix_memory_source_key", "memory", ["source_key"], unique=True)


def downgrade():
    op.drop_index("ix_memory_source_key", table_name="memory")
    op.drop_index("ix_memory_project_id", table_name="memory")
    op.drop_index("ix_memory_category", table_name="memory")
    op.drop_table("memory")
