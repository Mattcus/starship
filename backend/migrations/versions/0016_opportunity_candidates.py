"""Remember reviewed source links that did not become opportunities."""
from alembic import op
import sqlalchemy as sa


revision = "0016_opportunity_candidates"
down_revision = "0015_project_task_sections"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "opportunitycandidate" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "opportunitycandidate",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("canonical_url", sa.String(), nullable=False),
        sa.Column("source_id", sa.Integer(), sa.ForeignKey("opportunitysource.id"), nullable=True),
        sa.Column("content_hash", sa.String(), nullable=False, server_default=""),
        sa.Column("outcome", sa.String(), nullable=False, server_default="not_opportunity"),
        sa.Column("checked_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_opportunitycandidate_canonical_url", "opportunitycandidate", ["canonical_url"], unique=True)
    op.create_index("ix_opportunitycandidate_source_id", "opportunitycandidate", ["source_id"])


def downgrade() -> None:
    op.drop_table("opportunitycandidate")
