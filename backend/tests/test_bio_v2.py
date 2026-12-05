"""Phase 2 slice C: the bio library and drafts on the phone. Drafts use AI within the caps and are never sent."""
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine, select

from app import calendar_service, crew_life, opportunity_service
from app.api import common
from app.api.v2 import devices
from app.main import app
from app.models import Credit, NotificationSettings, Opportunity, ScheduleSettings, UserProfile


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(crew_life, "local_today", lambda session: date(2026, 12, 9))
    monkeypatch.setattr(calendar_service, "working_hours", lambda: {"timezone": "Australia/Melbourne", "start": "09:00", "end": "21:00"})
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(NotificationSettings(timezone="Australia/Melbourne"))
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


def test_profile_edits_keep_what_isnt_sent(client, db):
    first = client.get("/api/v2/bio").json()
    assert first["credits"] == [] and first["profile"]["tone_preferences"]  # the default tone is there
    edited = client.patch("/api/v2/bio", json={"bio": "  Composer and game maker.  "}).json()["profile"]
    assert edited["bio"] == "Composer and game maker." and edited["tone_preferences"] == first["profile"]["tone_preferences"]
    assert db.get(UserProfile, 1).bio == "Composer and game maker."  # the same profile the web app edits


def test_credits_add_once_hide_and_edit(client, db):
    body = {"title": "Bravado score", "role": "Composer", "kind": "game", "year": 2025, "client_id": "cr-1"}
    first = client.post("/api/v2/bio/credits", json=body)
    assert first.status_code == 201 and client.post("/api/v2/bio/credits", json=body).json()["id"] == first.json()["id"]
    assert len(db.exec(select(Credit)).all()) == 1
    hidden = client.patch(f"/api/v2/bio/credits/{first.json()['id']}", json={"use_in_pitches": False}).json()
    assert hidden["use_in_pitches"] is False and hidden["title"] == "Bravado score"
    cleared = client.patch(f"/api/v2/bio/credits/{first.json()['id']}", json={"year": None}).json()
    assert cleared["year"] is None and cleared["role"] == "Composer"
    assert client.post("/api/v2/bio/credits", json={"title": "X", "kind": "opera"}).status_code == 422
    assert client.patch("/api/v2/bio/credits/999", json={"title": "Y"}).status_code == 404


def test_drafts_are_written_saved_and_move_it_on(client, db, monkeypatch):
    item = Opportunity(title="Film Vic grant", pipeline_stage="interested")
    db.add(item)
    db.commit()

    async def fake_draft(session, opportunity, kind):
        return f"Dear panel, a {kind} for {opportunity.title}."
    monkeypatch.setattr(opportunity_service, "generate_draft", fake_draft)
    written = client.post(f"/api/v2/shuttle/opportunities/{item.id}/draft", json={"kind": "pitch"}).json()
    assert written["pitch_draft"] == "Dear panel, a pitch for Film Vic grant." and written["phone_stage"] == "drafting"
    mine = client.put(f"/api/v2/shuttle/opportunities/{item.id}/draft", json={"kind": "cover_letter", "text": "My own words. "}).json()
    assert mine["cover_letter_draft"] == "My own words." and mine["pitch_draft"].startswith("Dear panel")
    assert client.put(f"/api/v2/shuttle/opportunities/{item.id}/draft", json={"kind": "tweet", "text": "x"}).status_code == 422

    async def broken(session, opportunity, kind):
        raise RuntimeError("no model")
    monkeypatch.setattr(opportunity_service, "generate_draft", broken)
    failed = client.post(f"/api/v2/shuttle/opportunities/{item.id}/draft", json={"kind": "pitch"})
    assert failed.status_code == 502 and db.get(Opportunity, item.id).pitch_draft.startswith("Dear panel")  # the old draft is kept
