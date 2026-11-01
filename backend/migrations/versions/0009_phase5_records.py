"""Add proactive review state, contact book, opportunities, and pitch profile."""
from alembic import op
import sqlalchemy as sa

revision = "0009_phase5_records"
down_revision = "0008_calendar_colours"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "contact",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("organisation", sa.String(), nullable=False),
        sa.Column("field", sa.String(), nullable=False),
        sa.Column("role", sa.String(), nullable=False),
        sa.Column("contact_type", sa.String(), nullable=False),
        sa.Column("email", sa.String(), nullable=False),
        sa.Column("links", sa.String(), nullable=False),
        sa.Column("notes", sa.String(), nullable=False),
        sa.Column("last_contacted", sa.DateTime(timezone=True), nullable=True),
        sa.Column("relationship_status", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_contact_name", "contact", ["name"])
    op.create_table(
        "opportunity",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("opportunity_type", sa.String(), nullable=False),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("source_url", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=False),
        sa.Column("deadline", sa.Date(), nullable=True),
        sa.Column("event_date", sa.Date(), nullable=True),
        sa.Column("fit_score", sa.Integer(), nullable=True),
        sa.Column("fit_rationale", sa.String(), nullable=False),
        sa.Column("pipeline_stage", sa.String(), nullable=False),
        sa.Column("contact_id", sa.Integer(), sa.ForeignKey("contact.id"), nullable=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("project.id"), nullable=True),
        sa.Column("pitch_draft", sa.String(), nullable=False),
        sa.Column("cover_letter_draft", sa.String(), nullable=False),
        sa.Column("notes", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    for column in ("title", "pipeline_stage", "contact_id", "project_id"):
        op.create_index(f"ix_opportunity_{column}", "opportunity", [column])
    op.create_table(
        "userprofile",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("bio", sa.String(), nullable=False),
        sa.Column("skills", sa.String(), nullable=False),
        sa.Column("portfolio_links", sa.String(), nullable=False),
        sa.Column("tone_preferences", sa.String(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "proactivereview",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source_key", sa.String(), nullable=False, unique=True),
        sa.Column("crew_member_id", sa.Integer(), sa.ForeignKey("crewmember.id"), nullable=False),
        sa.Column("result", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_proactivereview_source_key", "proactivereview", ["source_key"], unique=True)
    op.create_index("ix_proactivereview_crew_member_id", "proactivereview", ["crew_member_id"])


def downgrade():
    op.drop_index("ix_proactivereview_crew_member_id", table_name="proactivereview")
    op.drop_index("ix_proactivereview_source_key", table_name="proactivereview")
    op.drop_table("proactivereview")
    op.drop_table("userprofile")
    for column in ("project_id", "contact_id", "pipeline_stage", "title"):
        op.drop_index(f"ix_opportunity_{column}", table_name="opportunity")
    op.drop_table("opportunity")
    op.drop_index("ix_contact_name", table_name="contact")
    op.drop_table("contact")
