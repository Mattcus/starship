"""Phase 2 slice A: the Shuttle pipeline on the phone. Rules only; every write safe to resend."""
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine, select

from app import bridge_plan, calendar_service, crew_life, shuttle
from app.api import common
from app.api.v2 import devices
from app.main import app
from app.models import NotificationSettings, Opportunity, ScheduleSettings

TODAY = date(2026, 12, 9)
NOW = datetime.now(timezone.utc)  # follow-ups count from the real clock


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(crew_life, "local_today", lambda session: TODAY)
    monkeypatch.setattr(calendar_service, "working_hours", lambda: {"timezone": "Australia/Melbourne", "start": "09:00", "end": "21:00"})
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(NotificationSettings(timezone="Australia/Melbourne", quiet_hours="23:00-07:00"))
        session.add(ScheduleSettings())
        session.commit()
        yield session


@pytest.fixture
def client(db, monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, common.session_dep, lambda: db)
    monkeypatch.setenv("APP_PASSWORD", "open-sesame")
    devices._pair_failures.clear()
    client = TestClient(app)
    token = client.post("/api/v2/devices/pair", json={"password": "open-sesame", "name": "Test"}).json()["token"]
    client.headers["Authorization"] = f"Bearer {token}"
    return client


def make(db, title, stage="new", reason="", days_ago=0, **extra) -> Opportunity:
    item = Opportunity(title=title, pipeline_stage=stage, closed_reason=reason, updated_at=NOW - timedelta(days=days_ago), **extra)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def test_server_stages_show_under_the_design_names(db):
    cases = [("new", "", "found"), ("interested", "", "shortlisted"), ("drafting", "", "drafting"), ("applied", "", "sent"),
             ("follow_up", "", "follow_up"), ("closed", "won", "won"), ("closed", "no_reply", "lost"), ("closed", "rejected", "lost"),
             ("closed", "not_available", "parked"), ("closed", "deadline_passed", "closed"), ("declined", "not_interested", "closed")]
    for stage, reason, expected in cases:
        assert shuttle.phone_stage(Opportunity(title="x", pipeline_stage=stage, closed_reason=reason)) == expected
    archived = Opportunity(title="x", pipeline_stage="archived", revisit_on=TODAY)
    assert shuttle.phone_stage(archived) == "parked"


def test_board_groups_everything_and_flags_follow_ups(client, db):
    make(db, "Animation callout")
    make(db, "Festival grant", "applied", days_ago=8)
    make(db, "Fresh pitch", "applied", days_ago=2)
    make(db, "Old gig", "closed", "won", outcome_value_cents=50000)
    board = client.get("/api/v2/shuttle").json()
    stages = {stage["key"]: stage for stage in board["stages"]}
    assert list(stages) == list(shuttle.STAGES)
    assert [row["title"] for row in stages["found"]["items"]] == ["Animation callout"]
    sent = {row["title"]: row for row in stages["sent"]["items"]}
    assert sent["Festival grant"]["follow_up_due"] and not sent["Fresh pitch"]["follow_up_due"]
    assert sent["Festival grant"]["days_waiting"] == 8
    assert board["follow_ups"] == [sent["Festival grant"]["id"]]
    assert stages["won"]["items"][0]["outcome_value_cents"] == 50000


def test_adding_is_safe_to_resend_and_goes_to_shortlisted(client, db):
    body = {"title": "Storyboard artist", "organisation": "Studio X", "deadline": "2026-12-20", "client_id": "o-1"}
    first = client.post("/api/v2/shuttle/opportunities", json=body)
    assert first.status_code == 201 and first.json()["phone_stage"] == "shortlisted"
    assert client.post("/api/v2/shuttle/opportunities", json=body).json()["id"] == first.json()["id"]
    assert len(db.exec(select(Opportunity)).all()) == 1
    saved = db.get(Opportunity, first.json()["id"])
    assert saved.room == "shuttle" and saved.source == "manual" and saved.deadline == date(2026, 12, 20)
    assert client.post("/api/v2/shuttle/opportunities", json={"title": "Odd", "opportunity_type": "lottery"}).status_code == 422


def test_moving_along_and_back_from_closed(client, db):
    item = make(db, "Comic anthology")
    for _ in range(2):
        moved = client.post(f"/api/v2/shuttle/opportunities/{item.id}/move", json={"to": "shortlisted"}).json()
    assert moved["phone_stage"] == "shortlisted" and db.get(Opportunity, item.id).recommendation_feedback == "useful"
    assert client.post(f"/api/v2/shuttle/opportunities/{item.id}/move", json={"to": "won"}).status_code == 422
    won = client.post(f"/api/v2/shuttle/opportunities/{item.id}/outcome", json={"outcome": "won", "value_cents": 120000}).json()
    assert won["phone_stage"] == "won" and won["outcome_value_cents"] == 120000
    back = client.post(f"/api/v2/shuttle/opportunities/{item.id}/move", json={"to": "sent"}).json()
    saved = db.get(Opportunity, item.id)
    assert back["phone_stage"] == "sent" and saved.closed_reason == "" and saved.outcome_value_cents is None and saved.auto_close_off


def test_park_until_a_date_then_reopen(client, db):
    item = make(db, "Residency", "interested")
    parked = client.post(f"/api/v2/shuttle/opportunities/{item.id}/park", json={"revisit_on": "2027-03-01", "reason": "Next round"}).json()
    assert parked["phone_stage"] == "parked" and parked["revisit_on"] == "2027-03-01"
    for _ in range(2):
        reopened = client.post(f"/api/v2/shuttle/opportunities/{item.id}/reopen").json()
    assert reopened["phone_stage"] == "shortlisted"


def test_follow_up_reaches_the_bridge_and_done_restarts_the_week(client, db):
    item = make(db, "Festival grant", "applied", days_ago=9, organisation="Film Vic")
    make(db, "Fresh pitch", "applied", days_ago=3)
    found = [row for row in bridge_plan.candidates(db, TODAY) if row["kind"] == "follow_up"]
    assert len(found) == 1 and found[0]["opportunity_id"] == item.id and found[0]["room"] == "shuttle"
    assert found[0]["title"] == "Follow up: Festival grant"
    answer = {"key": found[0]["key"], "kind": "follow_up", "response": "done", "opportunity_id": item.id}
    assert client.post("/api/v2/suggestions/answer", json=answer).status_code == 200
    saved = db.get(Opportunity, item.id)
    assert saved.pipeline_stage == "follow_up" and not shuttle.follow_up_due(saved, datetime.now(timezone.utc))


def test_unknown_opportunity_is_404(client):
    assert client.get("/api/v2/shuttle/opportunities/999").status_code == 404
    assert client.post("/api/v2/shuttle/opportunities/999/move", json={"to": "sent"}).status_code == 404
