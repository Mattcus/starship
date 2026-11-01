"""Add scheduled crew meetings, reminders, and Web Push subscriptions."""
from alembic import op
import sqlalchemy as sa

revision = "0005_phase3"
down_revision = "0004_team_chat"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "meeting",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("recurrence", sa.String(), nullable=False),
        sa.Column("attendee_ids", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("transcript", sa.String(), nullable=False),
        sa.Column("summary", sa.String(), nullable=False),
        sa.Column("action_items", sa.String(), nullable=False),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_meeting_scheduled_at", "meeting", ["scheduled_at"])
    op.create_index("ix_meeting_status", "meeting", ["status"])
    op.create_table(
        "nudge",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("message", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("crew_member_id", sa.Integer(), sa.ForeignKey("crewmember.id"), nullable=True),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("source_key", sa.String(), nullable=True, unique=True),
        sa.Column("snoozed_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("push_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    for column in ("kind", "crew_member_id", "status", "source_key", "created_at"):
        op.create_index(f"ix_nudge_{column}", "nudge", [column], unique=column == "source_key")
    op.create_table(
        "pushsubscription",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("endpoint", sa.String(), nullable=False, unique=True),
        sa.Column("subscription_json", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_pushsubscription_endpoint", "pushsubscription", ["endpoint"], unique=True)
    op.create_table(
        "notificationsettings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("quiet_hours", sa.String(), nullable=False),
        sa.Column("timezone", sa.String(), nullable=False),
        sa.Column("max_per_day", sa.Integer(), nullable=False),
        sa.Column("vapid_private_key", sa.String(), nullable=False),
        sa.Column("vapid_public_key", sa.String(), nullable=False),
    )


def downgrade():
    op.drop_table("notificationsettings")
    op.drop_index("ix_pushsubscription_endpoint", table_name="pushsubscription")
    op.drop_table("pushsubscription")
    for column in ("created_at", "source_key", "status", "crew_member_id", "kind"):
        op.drop_index(f"ix_nudge_{column}", table_name="nudge")
    op.drop_table("nudge")
    op.drop_index("ix_meeting_status", table_name="meeting")
    op.drop_index("ix_meeting_scheduled_at", table_name="meeting")
    op.drop_table("meeting")
