"""The prompts on Today: each gap appears from real data, goes away when it's fixed, and stays quiet when waved away."""
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine

from app import calendar_service, checklist, crew_life
from app.api import common
from app.main import app
from app.models import (CalendarEvent, CalendarRole, CalendarSyncStatus, Credit, EventRule, FinancialProfile, Opportunity,
                        Project, ProjectTask, ProposedBlock, ScheduleSettings, UserProfile)

TODAY = date(2026, 11, 5)
NOW = datetime(2026, 11, 5, 1, 0, tzinfo=timezone.utc)


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(crew_life, "local_today", lambda session: TODAY)
    monkeypatch.setattr(calendar_service, "configured", lambda: True)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(CalendarSyncStatus(synced_at=NOW))
        session.commit()
        yield session


def keys(db):
    return [item["key"] for item in checklist.summary(db, NOW)["items"]]


def item(db, key):
    return next(row for row in checklist.summary(db, NOW)["items"] if row["key"] == key)


def add(db, row):
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def test_project_with_no_tasks_goes_away_once_it_has_one(db):
    project = add(db, Project(title="Bravado", status="active"))
    add(db, Project(title="Someday idea", status="idea"))
    assert "Bravado" in item(db, "project-tasks")["detail"] and "Someday" not in item(db, "project-tasks")["detail"]
    assert item(db, "project-tasks")["action"]["project_id"] == project.id
    add(db, ProjectTask(project_id=project.id, title="Write theme"))
    assert "project-tasks" not in keys(db)


def test_upcoming_shows_ask_for_times_and_main_focus(db):
    show = add(db, Project(title="Georgy Girl", status="active"))
    opening = add(db, ProjectTask(project_id=show.id, title="Opening Night", due_date=TODAY + timedelta(days=1)))
    add(db, ProjectTask(project_id=show.id, title="Show 1", due_date=TODAY - timedelta(days=3), status="done"))
    assert "1 show" in item(db, "show-times")["title"]
    assert "Georgy Girl" in item(db, "focus-suggest")["title"]
    opening.start_time = "19:30"
    show.priority, show.focus_until = "main", date(2026, 11, 21)
    db.add_all([opening, show])
    db.commit()
    found = keys(db)
    assert "show-times" not in found and "focus-suggest" not in found and "focus-end" not in found


def test_main_focus_without_an_end_date_is_flagged(db):
    add(db, Project(title="Film shoot", status="active", priority="main"))
    assert "focus-end" in keys(db)


def test_guessed_calendars_and_unlinked_events(db):
    add(db, Project(title="Bravado", status="active"))
    def event(title, calendar):
        return CalendarEvent(external_key=title, uid=title, title=title, calendar_name=calendar, start_at=NOW + timedelta(days=1), end_at=NOW + timedelta(days=1, hours=1))
    add(db, event("Bravado session", "Studio"))
    add(db, event("Mystery meeting", "Studio"))
    add(db, event("Family Dinner", "Home"))
    add(db, CalendarRole(calendar_name="Studio", role="project"))
    add(db, CalendarRole(calendar_name="Home", role="personal"))
    assert "calendar-roles" not in keys(db)
    links = item(db, "event-links")
    assert links["members"] == ["mystery meeting"]
    add(db, EventRule(title_key="mystery meeting", title="Mystery meeting", project_id=1))
    assert "event-links" not in keys(db)
    add(db, event("Grant application: first draft", "Studio"))
    add(db, ProposedBlock(title="Grant application: first draft", start_at=NOW, end_at=NOW, status="approved", external_uid="Grant application: first draft"))
    assert "event-links" not in keys(db)
    add(db, event("New thing", "Unknown"))
    assert item(db, "calendar-roles")["members"] == ["Unknown"]


def test_opportunities_to_review_name_what_closes_soon_and_cannot_be_ignored(db):
    add(db, Opportunity(title="BitSummit", deadline=TODAY + timedelta(days=1), source_url="a"))
    add(db, Opportunity(title="Later grant", deadline=TODAY + timedelta(days=60), source_url="b"))
    add(db, Opportunity(title="Applied thing", pipeline_stage="applied", updated_at=NOW - timedelta(days=45)))
    review = item(db, "opportunity-review")
    assert review["title"] == "2 opportunities to review" and "BitSummit" in review["detail"] and "Later grant" not in review["detail"]
    assert review["can_ignore"] is False
    with pytest.raises(ValueError):
        checklist.not_needed(db, "opportunity-review")
    assert item(db, "opportunity-results")["action"]["tab"] == "view:waiting"


def test_duplicates_and_filled_in_details_clear(db):
    add(db, Opportunity(title="Music Jam #8", pipeline_stage="interested"))
    add(db, Opportunity(title="Music Jam 9", pipeline_stage="new"))
    assert "opportunity-doubles" not in keys(db)
    add(db, Opportunity(title="Music Jam 8", pipeline_stage="new"))
    assert "opportunity-doubles" in keys(db)
    assert item(db, "profile")["members"] == ["bio", "skills", "portfolio_links", "location"]
    add(db, UserProfile(bio="Composer", skills="Scoring", portfolio_links="x", location="Melbourne"))
    add(db, Credit(title="Georgy Girl"))
    add(db, ScheduleSettings())
    add(db, FinancialProfile(replacement_income_target=6000, leave_by=date(2028, 1, 1), monthly_expenses=3000))
    found = keys(db)
    for key in ("profile", "credits", "creative-hours", "income-target", "leave-date", "expenses"):
        assert key not in found


def test_stale_or_missing_calendar_is_flagged(db, monkeypatch):
    assert "calendar-sync" not in keys(db)
    assert "calendar-sync" in [row["key"] for row in checklist.summary(db, NOW + timedelta(days=3))["items"]]
    monkeypatch.setattr(calendar_service, "configured", lambda: False)
    assert "calendar-connect" in keys(db)


def test_later_returns_after_a_week_and_not_needed_only_returns_for_something_new(db, monkeypatch):
    add(db, Project(title="Old project", status="active"))
    checklist.later(db, "credits")
    assert "credits" not in keys(db)
    assert checklist.summary(db, NOW)["set_aside"] == 1
    monkeypatch.setattr(crew_life, "local_today", lambda session: TODAY + timedelta(days=8))
    assert "credits" in keys(db)
    monkeypatch.setattr(crew_life, "local_today", lambda session: TODAY)

    checklist.not_needed(db, "project-tasks")
    assert "project-tasks" not in keys(db)
    add(db, Project(title="New project", status="active"))
    fresh = item(db, "project-tasks")
    assert "New project" in fresh["detail"] and "Old project" not in fresh["detail"]

    checklist.bring_back(db)
    assert "Old project" in item(db, "project-tasks")["detail"]


def test_the_api_gives_the_list_and_refuses_unknown_set_asides(db, monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, common.session_dep, lambda: db)
    monkeypatch.setitem(app.dependency_overrides, common.require_auth, lambda: None)
    client = TestClient(app)
    data = client.get("/api/checklist").json()
    assert data["items"] and all(row["action"]["label"] for row in data["items"])
    ranks = [row["rank"] for row in data["items"]]
    assert ranks == sorted(ranks)
    assert client.post("/api/checklist/credits/not-needed").status_code == 200
    assert client.post("/api/checklist/made-up/not-needed").status_code == 422
    assert client.post("/api/checklist/bring-back").json()["set_aside"] == 0
