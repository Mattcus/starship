"""Phase 3 extra: how each piece is drawn on Marcus's figure.

Additive only: one JSON text column on wardrobeitem (sleeves, neckline, fit, length, pattern, exact colour). Empty
means "draw it the usual way for its kind". The server's startup (add_missing_columns) may already have added it.
"""
from alembic import op
import sqlalchemy as sa


revision = "0035_piece_look"
down_revision = "0034_wishlist"
branch_labels = None
depends_on = None


def upgrade() -> None:
    present = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("wardrobeitem")}
    if "look" not in present:
        with op.batch_alter_table("wardrobeitem") as batch:
            batch.add_column(sa.Column("look", sa.String(), nullable=False, server_default="{}"))


def downgrade() -> None:
    # Additive-only project: never drop columns holding Marcus's data.
    pass
