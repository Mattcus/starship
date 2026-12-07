"""Rewards: trophies and badges, unlocked decorations and crew looks, optional real treats

Additive only. The server's startup (create_all) may already have made the tables, so it checks first.
"""
from alembic import op
import sqlalchemy as sa


revision = "0052_rewards"
down_revision = "0051_library"
branch_labels = None
depends_on = None


def _placed() -> list:
    return [sa.Column("room", sa.String(), nullable=False, server_default=""),
            sa.Column("track", sa.String(), nullable=False, server_default="life"),
            sa.Column("owner", sa.String(), nullable=False, server_default="marcus"),
            sa.Column("sharing", sa.String(), nullable=False, server_default="private"),
            sa.Column("id", sa.Integer(), primary_key=True)]


def _tail(source: str) -> list:
    return [sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("tags", sa.String(), nullable=False, server_default=""),
            sa.Column("source", sa.String(), nullable=False, server_default=source)]


def upgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "trophy" not in tables:
        op.create_table(
            "trophy", *_placed(),
            sa.Column("key", sa.String(), nullable=False, server_default=""),
            sa.Column("kind", sa.String(), nullable=False, server_default="trophy"),
            sa.Column("tier", sa.String(), nullable=False, server_default="bronze"),
            sa.Column("title", sa.String(), nullable=False, server_default=""),
            sa.Column("detail", sa.String(), nullable=False, server_default=""),
            sa.Column("earned_on", sa.Date(), nullable=True),
            sa.Column("seen", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("unlock_key", sa.String(), nullable=False, server_default=""),
            *_tail("rule:rewards"),
        )
        op.create_index("ix_trophy_room", "trophy", ["room"])
        op.create_index("ix_trophy_key", "trophy", ["key"])
    if "unlock" not in tables:
        op.create_table(
            "unlock", *_placed(),
            sa.Column("key", sa.String(), nullable=False, server_default=""),
            sa.Column("kind", sa.String(), nullable=False, server_default="decor"),
            sa.Column("part", sa.String(), nullable=False, server_default=""),
            sa.Column("option", sa.String(), nullable=False, server_default=""),
            sa.Column("label", sa.String(), nullable=False, server_default=""),
            sa.Column("trophy_id", sa.Integer(), nullable=True),
            sa.Column("earned_on", sa.Date(), nullable=True),
            *_tail("rule:rewards"),
        )
        op.create_index("ix_unlock_room", "unlock", ["room"])
        op.create_index("ix_unlock_key", "unlock", ["key"])
    if "treat" not in tables:
        op.create_table(
            "treat", *_placed(),
            sa.Column("client_id", sa.String(), nullable=False, server_default=""),
            sa.Column("title", sa.String(), nullable=False, server_default=""),
            sa.Column("for_kind", sa.String(), nullable=False, server_default="other"),
            sa.Column("for_id", sa.Integer(), nullable=True),
            sa.Column("for_title", sa.String(), nullable=False, server_default=""),
            sa.Column("cost_cents", sa.Integer(), nullable=True),
            sa.Column("status", sa.String(), nullable=False, server_default="waiting"),
            sa.Column("earned_on", sa.Date(), nullable=True),
            sa.Column("had_on", sa.Date(), nullable=True),
            *_tail("phone"),
        )
        op.create_index("ix_treat_room", "treat", ["room"])
        op.create_index("ix_treat_client_id", "treat", ["client_id"])
    if "rewardsettings" not in tables:
        op.create_table(
            "rewardsettings",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("treats_on", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )


def downgrade() -> None:
    pass
