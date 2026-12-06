"""Phase 2 slice E: Comms. The channels Marcus sets up, and the content calendar and ideas.

Additive only: two new tables. The server's startup (create_all) may already have made them, so each step checks first.
"""
from alembic import op
import sqlalchemy as sa


revision = "0026_comms"
down_revision = "0025_credit_client_id"
branch_labels = None
depends_on = None


def _shared() -> list[sa.Column]:
    return [
        sa.Column("room", sa.String(), nullable=False, server_default=""),
        sa.Column("track", sa.String(), nullable=False, server_default="life"),
        sa.Column("owner", sa.String(), nullable=False, server_default="marcus"),
        sa.Column("sharing", sa.String(), nullable=False, server_default="private"),
        sa.Column("client_id", sa.String(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("tags", sa.String(), nullable=False, server_default=""),
        sa.Column("source", sa.String(), nullable=False, server_default="phone"),
    ]


def upgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "contentchannel" not in tables:
        op.create_table(
            "contentchannel",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.String(), nullable=False),
            sa.Column("kind", sa.String(), nullable=False, server_default="social"),
            sa.Column("side", sa.String(), nullable=False, server_default="personal"),
            sa.Column("link", sa.String(), nullable=False, server_default=""),
            sa.Column("cadence", sa.String(), nullable=False, server_default=""),
            sa.Column("status", sa.String(), nullable=False, server_default="active"),
            sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
            *_shared(),
        )
        for column in ("status", "client_id", "room"):
            op.create_index(f"ix_contentchannel_{column}", "contentchannel", [column])
    if "contentpost" not in tables:
        op.create_table(
            "contentpost",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("title", sa.String(), nullable=False),
            sa.Column("notes", sa.String(), nullable=False, server_default=""),
            sa.Column("caption", sa.String(), nullable=False, server_default=""),
            sa.Column("status", sa.String(), nullable=False, server_default="idea"),
            sa.Column("side", sa.String(), nullable=False, server_default="personal"),
            sa.Column("channel_id", sa.Integer(), sa.ForeignKey("contentchannel.id"), nullable=True),
            sa.Column("group_id", sa.Integer(), nullable=True),
            sa.Column("planned_on", sa.Date(), nullable=True),
            sa.Column("posted_on", sa.Date(), nullable=True),
            sa.Column("post_url", sa.String(), nullable=False, server_default=""),
            sa.Column("origin", sa.String(), nullable=False, server_default=""),
            *_shared(),
        )
        for column in ("status", "channel_id", "group_id", "planned_on", "client_id", "room"):
            op.create_index(f"ix_contentpost_{column}", "contentpost", [column])


def downgrade() -> None:
    # Additive only: never drop Marcus's data.
    pass
