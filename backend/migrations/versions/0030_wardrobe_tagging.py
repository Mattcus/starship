"""Phase 3 slice B: the Stylist tags clothes from their photos.

Additive only: three columns on wardrobeitem. The server's startup (add_missing_columns) may already have added them.
"""
from alembic import op
import sqlalchemy as sa


revision = "0030_wardrobe_tagging"
down_revision = "0029_wardrobe"
branch_labels = None
depends_on = None


def upgrade() -> None:
    present = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("wardrobeitem")}
    with op.batch_alter_table("wardrobeitem") as batch:
        if "ai_attempts" not in present:
            batch.add_column(sa.Column("ai_attempts", sa.Integer(), nullable=False, server_default="0"))
        if "ai_source" not in present:
            batch.add_column(sa.Column("ai_source", sa.String(), nullable=False, server_default=""))
        if "ai_tried_at" not in present:
            batch.add_column(sa.Column("ai_tried_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    # Additive-only project: never drop columns holding Marcus's data.
    pass
