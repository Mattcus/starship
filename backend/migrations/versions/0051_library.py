"""Library: skills with level checklists, practice time and the learning list

Additive only. The server's startup (create_all) may already have made the tables, so it checks first.
"""
from alembic import op
import sqlalchemy as sa


revision = "0051_library"
down_revision = "0050_rec"
branch_labels = None
depends_on = None


def _shared() -> list:
    return [sa.Column("room", sa.String(), nullable=False, server_default=""),
            sa.Column("track", sa.String(), nullable=False, server_default="life"),
            sa.Column("owner", sa.String(), nullable=False, server_default="marcus"),
            sa.Column("sharing", sa.String(), nullable=False, server_default="private"),
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("client_id", sa.String(), nullable=False, server_default="")]


def _tail() -> list:
    return [sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("tags", sa.String(), nullable=False, server_default=""),
            sa.Column("source", sa.String(), nullable=False, server_default="phone")]


def upgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "skill" not in tables:
        op.create_table(
            "skill", *_shared(),
            sa.Column("title", sa.String(), nullable=False, server_default=""),
            sa.Column("area", sa.String(), nullable=False, server_default=""),
            sa.Column("why", sa.String(), nullable=False, server_default=""),
            sa.Column("level", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("minutes_week", sa.Integer(), nullable=False, server_default="60"),
            sa.Column("card_id", sa.Integer(), nullable=True),
            sa.Column("notes", sa.String(), nullable=False, server_default=""),
            sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
            *_tail(),
        )
        op.create_index("ix_skill_room", "skill", ["room"])
        op.create_index("ix_skill_client_id", "skill", ["client_id"])
    if "skilllevel" not in tables:
        op.create_table(
            "skilllevel", *_shared(),
            sa.Column("skill_id", sa.Integer(), nullable=False),
            sa.Column("level", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("title", sa.String(), nullable=False, server_default=""),
            sa.Column("done", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("done_on", sa.Date(), nullable=True),
            sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
            *_tail(),
        )
        op.create_index("ix_skilllevel_room", "skilllevel", ["room"])
        op.create_index("ix_skilllevel_client_id", "skilllevel", ["client_id"])
        op.create_index("ix_skilllevel_skill_id", "skilllevel", ["skill_id"])
    if "practicelog" not in tables:
        op.create_table(
            "practicelog", *_shared(),
            sa.Column("skill_id", sa.Integer(), nullable=False),
            sa.Column("on", sa.Date(), nullable=False),
            sa.Column("minutes", sa.Integer(), nullable=False, server_default="30"),
            sa.Column("note", sa.String(), nullable=False, server_default=""),
            *_tail(),
        )
        op.create_index("ix_practicelog_room", "practicelog", ["room"])
        op.create_index("ix_practicelog_client_id", "practicelog", ["client_id"])
        op.create_index("ix_practicelog_skill_id", "practicelog", ["skill_id"])
    if "learnitem" not in tables:
        op.create_table(
            "learnitem", *_shared(),
            sa.Column("skill_id", sa.Integer(), nullable=True),
            sa.Column("kind", sa.String(), nullable=False, server_default="course"),
            sa.Column("title", sa.String(), nullable=False, server_default=""),
            sa.Column("link", sa.String(), nullable=False, server_default=""),
            sa.Column("status", sa.String(), nullable=False, server_default="want"),
            sa.Column("percent", sa.Integer(), nullable=True),
            sa.Column("notes", sa.String(), nullable=False, server_default=""),
            sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
            *_tail(),
        )
        op.create_index("ix_learnitem_room", "learnitem", ["room"])
        op.create_index("ix_learnitem_client_id", "learnitem", ["client_id"])
        op.create_index("ix_learnitem_skill_id", "learnitem", ["skill_id"])
        op.create_index("ix_learnitem_status", "learnitem", ["status"])


def downgrade() -> None:
    pass  # never drop Marcus's data
