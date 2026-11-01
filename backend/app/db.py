"""SQLite engine and schema initialization."""
import os
from pathlib import Path

from sqlalchemy import inspect, text
from sqlmodel import SQLModel, create_engine

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./starship.db")
connect_args = {"check_same_thread": False, "timeout": 30} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)


def init_db() -> None:
    SQLModel.metadata.create_all(engine)
    # create_all does not add columns to existing tables. Keep older local
    # Starship databases compatible with additive calendar metadata updates.
    if "calendarevent" in inspect(engine).get_table_names():
        columns = {column["name"] for column in inspect(engine).get_columns("calendarevent")}
        if "calendar_color" not in columns:
            with engine.begin() as connection:
                connection.execute(text("ALTER TABLE calendarevent ADD COLUMN calendar_color VARCHAR NOT NULL DEFAULT ''"))
    if "project" in inspect(engine).get_table_names():
        columns = {column["name"] for column in inspect(engine).get_columns("project")}
        with engine.begin() as connection:
            for name in ("deadline_status", "scope_status"):
                if name not in columns:
                    connection.execute(text(f"ALTER TABLE project ADD COLUMN {name} VARCHAR NOT NULL DEFAULT 'unknown'"))
            if "work_type" not in columns:
                connection.execute(text("ALTER TABLE project ADD COLUMN work_type VARCHAR NOT NULL DEFAULT 'unspecified'"))
    if "projecttask" in inspect(engine).get_table_names():
        columns = {column["name"] for column in inspect(engine).get_columns("projecttask")}
        if "section" not in columns:
            with engine.begin() as connection:
                connection.execute(text("ALTER TABLE projecttask ADD COLUMN section VARCHAR NOT NULL DEFAULT ''"))
    # Additive compatibility for local databases created before opportunity
    # intelligence fields were introduced. Alembic remains the canonical path.
    if "opportunity" in inspect(engine).get_table_names():
        columns = {column["name"] for column in inspect(engine).get_columns("opportunity")}
        additions = {
            "category": "VARCHAR NOT NULL DEFAULT ''",
            "opportunity_fit_score": "INTEGER",
            "source_content_hash": "VARCHAR NOT NULL DEFAULT ''",
            "event_start_at": "DATETIME",
            "event_end_at": "DATETIME",
            "matched_projects": "VARCHAR NOT NULL DEFAULT '[]'",
            "geographic_scope": "VARCHAR NOT NULL DEFAULT ''",
            "remote_eligibility": "VARCHAR NOT NULL DEFAULT 'unknown'",
            "organisation": "VARCHAR NOT NULL DEFAULT ''",
            "compensation": "VARCHAR NOT NULL DEFAULT ''",
            "eligibility_status": "VARCHAR NOT NULL DEFAULT 'unknown'",
            "estimated_effort_hours": "FLOAT",
            "estimated_expenses": "VARCHAR NOT NULL DEFAULT ''",
            "confidence": "INTEGER NOT NULL DEFAULT 0",
            "action_priority_score": "INTEGER NOT NULL DEFAULT 0",
            "recommended_next_action": "VARCHAR NOT NULL DEFAULT ''",
            "supporting_evidence": "VARCHAR NOT NULL DEFAULT ''",
            "score_dimensions": "VARCHAR NOT NULL DEFAULT '{}'",
            "first_seen_at": "DATETIME",
            "last_verified_at": "DATETIME",
            "source_id": "INTEGER",
            "canonical_url": "VARCHAR NOT NULL DEFAULT ''",
            "recommendation_feedback": "VARCHAR NOT NULL DEFAULT ''",
            "recommended_by": "VARCHAR NOT NULL DEFAULT ''",
        }
        with engine.begin() as connection:
            for name, definition in additions.items():
                if name not in columns:
                    connection.execute(text(f"ALTER TABLE opportunity ADD COLUMN {name} {definition}"))
            connection.execute(text("CREATE INDEX IF NOT EXISTS ix_opportunity_source_id ON opportunity (source_id)"))
            connection.execute(text("CREATE INDEX IF NOT EXISTS ix_opportunity_canonical_url ON opportunity (canonical_url)"))
    if "userprofile" in inspect(engine).get_table_names():
        columns = {column["name"] for column in inspect(engine).get_columns("userprofile")}
        additions = {
            "location": "VARCHAR NOT NULL DEFAULT 'Melbourne, Victoria, Australia'",
            "geographic_preferences": "VARCHAR NOT NULL DEFAULT ''",
            "professional_priorities": "VARCHAR NOT NULL DEFAULT ''",
            "flexibility_preferences": "VARCHAR NOT NULL DEFAULT ''",
            "scoring_weights": "VARCHAR NOT NULL DEFAULT '{\"financial\":25,\"flexibility\":20,\"skills\":20,\"strategic\":15,\"feasibility\":10,\"efficiency\":10}'",
        }
        with engine.begin() as connection:
            for name, definition in additions.items():
                if name not in columns:
                    # The JSON default contains colons, which SQLAlchemy's
                    # text() parser mistakes for named bind parameters. This
                    # is static schema SQL, so execute it through the DBAPI.
                    connection.exec_driver_sql(f"ALTER TABLE userprofile ADD COLUMN {name} {definition}")
    if "opportunitysource" in inspect(engine).get_table_names():
        columns = {column["name"] for column in inspect(engine).get_columns("opportunitysource")}
        with engine.begin() as connection:
            if "last_content_hash" not in columns:
                connection.execute(text("ALTER TABLE opportunitysource ADD COLUMN last_content_hash VARCHAR NOT NULL DEFAULT ''"))
            if "last_changed_at" not in columns:
                connection.execute(text("ALTER TABLE opportunitysource ADD COLUMN last_changed_at DATETIME"))
