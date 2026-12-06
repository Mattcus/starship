"""Phase 3 slice C: the cached Melbourne forecast.

Additive only: one new table. The server's startup (create_all) may already have made it, so it checks first.
"""
from alembic import op
import sqlalchemy as sa


revision = "0031_weather"
down_revision = "0030_wardrobe_tagging"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "weathercache" in set(sa.inspect(op.get_bind()).get_table_names()):
        return
    op.create_table(
        "weathercache",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("forecast_date", sa.String(), nullable=False),
        sa.Column("source", sa.String(), nullable=False, server_default="open-meteo"),
        sa.Column("summary", sa.String(), nullable=False, server_default="{}"),
        sa.Column("hourly", sa.String(), nullable=False, server_default="[]"),
        sa.Column("fetched_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_weathercache_forecast_date", "weathercache", ["forecast_date"])
    op.create_index("ix_weathercache_fetched_at", "weathercache", ["fetched_at"])


def downgrade() -> None:
    # Additive only: never drop Marcus's data.
    pass
