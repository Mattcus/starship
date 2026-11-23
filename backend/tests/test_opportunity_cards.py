"""Deciding on opportunities as cards, the brief, and activating one as a mission."""
import json
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine, select

from app import crew_life, opportunity_cards
from app.api import common
from app.main import app
from app.models import CalendarSyncStatus, MissionStep, Opportunity, Project, ProjectTask

TODAY = date(2026, 11, 24)


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(crew_life, "local_today", lambda session: TODAY)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(CalendarSyncStatus(synced_at=datetime.now(timezone.utc)))
        session.commit()
        yield session


@pytest.fixture
def client(db, monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, common.session_dep, lambda: db)
    monkeypatch.setitem(app.dependency_overrides, common.require_auth, lambda: None)
    return TestClient(app)


def add(db, row):
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def test_deck_puts_soon_closing_first_and_keeps_cards_short(client, db):
    add(db, Opportunity(title="Great fit, no rush", opportunity_fit_score=95, deadline=TODAY + timedelta(days=60)))
    add(db, Opportunity(title="Closing soon", opportunity_fit_score=60, deadline=TODAY + timedelta(days=3), recommended_by="Maya",
                        description="A grant for screen composers. " * 30, fit_rationale="Matches your Bravado work."))
    add(db, Opportunity(title="Already interested", pipeline_stage="interested"))
    deck = client.get("/api/opportunities/deck").json()
    assert [row["title"] for row in deck] == ["Closing soon", "Great fit, no rush"]
    first = deck[0]
    assert first["recommended_by"] == "Maya" and first["why"] == "Matches your Bravado work."
    assert len(first["what"]) <= opportunity_cards.SHORT and first["dates"][0] == {"label": "Closes", "date": "2026-11-27", "days": 3}
    assert [row["title"] for row in client.get("/api/opportunities/interested").json()] == ["Already interested"]


def test_decisions_move_cards_and_teach_scoring(client, db):
    yes, no, later = (add(db, Opportunity(title=title)) for title in ("Yes", "No", "Later"))
    assert client.post(f"/api/opportunities/{yes.id}/decide", json={"decision": "interested"}).json()["stage"] == "interested"
    assert client.post(f"/api/opportunities/{no.id}/decide", json={"decision": "not_interested"}).json()["stage"] == "declined"
    client.post(f"/api/opportunities/{later.id}/decide", json={"decision": "not_now", "revisit_on": "2027-02-01"})
    assert client.post(f"/api/opportunities/{yes.id}/decide", json={"decision": "maybe"}).status_code == 422
    for row in (yes, no, later):
        db.refresh(row)
    assert (yes.recommendation_feedback, no.recommendation_feedback, no.closed_reason) == ("useful", "not_useful", "not_interested")
    assert later.pipeline_stage == "closed" and later.closed_reason == "not_available" and later.revisit_on == date(2027, 2, 1)
    assert client.get("/api/opportunities/deck").json() == []


def test_activating_into_a_new_side_quest_makes_a_mission_with_steps(client, db):
    item = add(db, Opportunity(title="Screen Composers Grant", pipeline_stage="interested", deadline=TODAY + timedelta(days=20), estimated_effort_hours=6,
                               application_pack=json.dumps({"items": [{"title": "Artist statement", "status": "draft"}, {"title": "Budget", "status": "needs_you"}],
                                                            "check_first": ["Australian resident"], "how_to_apply": "Online form"})))
    made = client.post(f"/api/opportunities/{item.id}/activate", json={}).json()
    assert made["created_quest"]
    quest = db.get(Project, made["quest_id"])
    mission = db.get(ProjectTask, made["mission_id"])
    assert quest.title == "Screen Composers Grant" and quest.quest_type == "side" and quest.quest_active and quest.parent_id is None
    assert mission.title == "Apply: Screen Composers Grant" and mission.due_date == TODAY + timedelta(days=19) and mission.estimate_minutes == 360
    assert [step.title for step in db.exec(select(MissionStep).where(MissionStep.task_id == mission.id)).all()] == ["Artist statement", "Budget"]
    db.refresh(item)
    assert item.pipeline_stage == "drafting" and item.task_id == mission.id
    assert client.post(f"/api/opportunities/{item.id}/activate", json={}).status_code == 422

    brief = client.get(f"/api/opportunities/{item.id}/brief").json()
    assert brief["mission"]["title"] == mission.title and brief["requirements"] == ["Australian resident"]
    assert [row["title"] for row in brief["to_do"]] == ["Artist statement", "Budget"] and not brief["to_do_is_guess"]
    assert client.get(f"/api/projects/{quest.id}/opportunities").json()[0]["task_id"] == mission.id


def test_activating_an_event_into_an_existing_quest_books_the_date(client, db):
    jetlance = add(db, Project(title="JetLance", status="active"))
    jam = add(db, Opportunity(title="Music Jam", opportunity_type="game_jam", event_date=TODAY + timedelta(days=10), pipeline_stage="interested"))
    assert client.post(f"/api/opportunities/{jam.id}/activate", json={"quest_id": 999}).status_code == 422
    made = client.post(f"/api/opportunities/{jam.id}/activate", json={"quest_id": jetlance.id}).json()
    mission = db.get(ProjectTask, made["mission_id"])
    assert made["quest_id"] == jetlance.id and not made["created_quest"]
    assert mission.kind == "fixed" and mission.title == "Attend: Music Jam" and mission.due_date == TODAY + timedelta(days=10)
    brief = client.get(f"/api/opportunities/{jam.id}/brief").json()
    assert brief["is_event"] and brief["to_do_is_guess"] and brief["to_do"][0]["title"] == "Register or RSVP"
