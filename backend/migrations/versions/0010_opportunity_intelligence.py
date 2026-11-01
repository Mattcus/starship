"""Add source registry and opportunity intelligence metadata."""
from alembic import op
import sqlalchemy as sa

revision = "0010_opportunity_intelligence"
down_revision = "0009_phase5_records"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "opportunitysource",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("canonical_url", sa.String(), nullable=False),
        sa.Column("category", sa.String(), nullable=False),
        sa.Column("subcategory", sa.String(), nullable=False),
        sa.Column("geographic_scope", sa.String(), nullable=False),
        sa.Column("opportunity_types", sa.String(), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("collection_method", sa.String(), nullable=False),
        sa.Column("feed_url", sa.String(), nullable=False),
        sa.Column("api_url", sa.String(), nullable=False),
        sa.Column("search_query", sa.String(), nullable=False),
        sa.Column("auth_requirement", sa.String(), nullable=False),
        sa.Column("polling_interval_hours", sa.Integer(), nullable=False),
        sa.Column("keywords", sa.String(), nullable=False),
        sa.Column("project_tags", sa.String(), nullable=False),
        sa.Column("matching_rules", sa.String(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("verification_state", sa.String(), nullable=False),
        sa.Column("reliability", sa.Integer(), nullable=False),
        sa.Column("confidence", sa.Integer(), nullable=False),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_verified_url", sa.String(), nullable=False),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_content_hash", sa.String(), nullable=False),
        sa.Column("last_changed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.String(), nullable=False),
        sa.Column("consecutive_errors", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_opportunitysource_name", "opportunitysource", ["name"])
    op.create_index("ix_opportunitysource_canonical_url", "opportunitysource", ["canonical_url"], unique=True)
    op.add_column("opportunity", sa.Column("category", sa.String(), nullable=False, server_default=""))
    op.add_column("opportunity", sa.Column("opportunity_fit_score", sa.Integer(), nullable=True))
    op.add_column("opportunity", sa.Column("source_content_hash", sa.String(), nullable=False, server_default=""))
    op.add_column("opportunity", sa.Column("event_start_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("opportunity", sa.Column("event_end_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("opportunity", sa.Column("matched_projects", sa.String(), nullable=False, server_default="[]"))
    op.add_column("opportunity", sa.Column("geographic_scope", sa.String(), nullable=False, server_default=""))
    op.add_column("opportunity", sa.Column("remote_eligibility", sa.String(), nullable=False, server_default="unknown"))
    op.add_column("opportunity", sa.Column("organisation", sa.String(), nullable=False, server_default=""))
    op.add_column("opportunity", sa.Column("compensation", sa.String(), nullable=False, server_default=""))
    op.add_column("opportunity", sa.Column("eligibility_status", sa.String(), nullable=False, server_default="unknown"))
    op.add_column("opportunity", sa.Column("estimated_effort_hours", sa.Float(), nullable=True))
    op.add_column("opportunity", sa.Column("estimated_expenses", sa.String(), nullable=False, server_default=""))
    op.add_column("opportunity", sa.Column("confidence", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("opportunity", sa.Column("action_priority_score", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("opportunity", sa.Column("recommended_next_action", sa.String(), nullable=False, server_default=""))
    op.add_column("opportunity", sa.Column("supporting_evidence", sa.String(), nullable=False, server_default=""))
    op.add_column("opportunity", sa.Column("score_dimensions", sa.String(), nullable=False, server_default="{}"))
    op.add_column("opportunity", sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("opportunity", sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True))
    with op.batch_alter_table("opportunity") as batch_op:
        batch_op.add_column(sa.Column("source_id", sa.Integer(), sa.ForeignKey("opportunitysource.id", name="fk_opportunity_source_id_opportunitysource"), nullable=True))
    op.add_column("opportunity", sa.Column("canonical_url", sa.String(), nullable=False, server_default=""))
    op.create_index("ix_opportunity_source_id", "opportunity", ["source_id"])
    op.create_index("ix_opportunity_canonical_url", "opportunity", ["canonical_url"])
    op.execute("UPDATE opportunity SET first_seen_at = created_at WHERE first_seen_at IS NULL")
    op.add_column("userprofile", sa.Column("location", sa.String(), nullable=False, server_default="Melbourne, Victoria, Australia"))
    op.add_column("userprofile", sa.Column("geographic_preferences", sa.String(), nullable=False, server_default=""))
    op.add_column("userprofile", sa.Column("professional_priorities", sa.String(), nullable=False, server_default=""))
    op.add_column("userprofile", sa.Column("flexibility_preferences", sa.String(), nullable=False, server_default=""))
    op.add_column("userprofile", sa.Column("scoring_weights", sa.String(), nullable=False, server_default='{"financial":25,"flexibility":20,"skills":20,"strategic":15,"feasibility":10,"efficiency":10}'))


def downgrade():
    for name in ("scoring_weights", "flexibility_preferences", "professional_priorities", "geographic_preferences", "location"):
        op.drop_column("userprofile", name)
    op.drop_index("ix_opportunity_canonical_url", table_name="opportunity")
    op.drop_index("ix_opportunity_source_id", table_name="opportunity")
    for name in (
        "canonical_url", "source_id", "last_verified_at", "first_seen_at", "score_dimensions",
        "supporting_evidence", "recommended_next_action", "action_priority_score", "confidence",
        "estimated_expenses", "estimated_effort_hours", "eligibility_status", "compensation",
        "organisation", "remote_eligibility", "geographic_scope", "matched_projects", "event_end_at", "event_start_at", "opportunity_fit_score", "source_content_hash", "category",
    ):
        op.drop_column("opportunity", name)
    op.drop_index("ix_opportunitysource_canonical_url", table_name="opportunitysource")
    op.drop_index("ix_opportunitysource_name", table_name="opportunitysource")
    op.drop_table("opportunitysource")
