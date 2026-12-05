"""Slice D: Navigation on the phone. Calendar writes are replaced with a stand-in; iCloud is never touched."""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine

from app import calendar_service, crew_life, navigation
from app.api import common
from app.api.v2 import devices
from app.main import app
from app.models import (CalendarEvent, CalendarRole, EventRule, NotificationSettings, Project, ProjectTask, ProposedBlock,
                        ScheduleSettings)
from app.schedule import rule_key

ZONE = ZoneInfo("Australia/Melbourne")
MONDAY = date(2026, 12, 7)


def local(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=ZONE).astimezone(timezone.utc)


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(crew_life, "local_today", lambda session: MONDAY)
    monkeypatch.setattr(calendar_service, "working_hours", lambda: {"timezone": "Australia/Melbourne", "start": "09:00", "end": "21:00"})
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(NotificationSettings(timezone="Australia/Melbourne", quiet_hours="23:00-07:00"))
        session.add(ScheduleSettings())
        session.add(CalendarRole(calendar_name="BRX", role="day_job"))
        session.add(CalendarRole(calendar_name="Home", role="personal"))
        session.commit()
        yield session


@pytest.fixture
def ship(db):
    bravado = Project(id=1, title="Bravado Score", status="active", deadline=date(2026, 12, 20))
    db.add(bravado)
    db.add(ProjectTask(id=5, project_id=1, title="Score V1", status="in_progress"))
    db.add(CalendarEvent(id=10, external_key="k10", uid="u10", calendar_name="BRX", title="BRX shift",
                         start_at=local(MONDAY, 9), end_at=local(MONDAY, 17)))
    db.add(CalendarEvent(id=11, external_key="k11", uid="u11", calendar_name="Home", title="Bravado Score spotting session",
                         description="Bring the cue list.", start_at=local(MONDAY, 19), end_at=local(MONDAY, 20)))
    db.add(EventRule(title_key=rule_key("Bravado Score spotting session"), title="Bravado Score spotting session", important=True))
    db.add(ProposedBlock(id=20, title="Bravado Score: Score V1", project_id=1, task_id=5, status="proposed",
                         start_at=local(MONDAY + timedelta(days=1), 18), end_at=local(MONDAY + timedelta(days=1), 19, 30)))
    db.add(ProposedBlock(id=21, title="Old idea", status="rejected", start_at=local(MONDAY, 18), end_at=local(MONDAY, 19)))
    db.commit()
    return db


def test_week_view_has_events_ghosts_and_shading(ship):
    week = navigation.agenda(ship, MONDAY, 7)
    monday, tuesday = week["days"][0], week["days"][1]
    assert monday["day_type"]["key"] == "office"
    assert [event["title"] for event in monday["events"]] == ["BRX shift", "Bravado Score spotting session"]
    assert monday["events"][0]["track"] == "day_job"
    assert monday["events"][1]["room"] == "studio" and monday["events"][1]["important"]
    assert monday["blocks"] == []  # the skipped block is gone
    assert tuesday["blocks"][0]["title"] == "Bravado Score: Score V1" and tuesday["blocks"][0]["track"] == "creative"
    assert {"work", "commute", "after_work"} <= {segment["key"] for segment in monday["segments"]}


def test_month_view_leaves_out_shading(ship):
    month = navigation.agenda(ship, MONDAY, 35)
    assert len(month["days"]) == 35 and all(day["segments"] == [] for day in month["days"])


def test_event_detail_has_prep_notes(ship):
    detail = navigation.event_detail(ship, ship.get(CalendarEvent, 11))
    assert detail["project"] == "Bravado Score"
    assert "You marked this as worth preparing for." in detail["prep"]
    assert any("Score V1" in note for note in detail["prep"])
    assert "Bring the cue list." in detail["prep"]


@pytest.fixture
def client(db, monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, common.session_dep, lambda: db)
    monkeypatch.setenv("APP_PASSWORD", "open-sesame")
    devices._pair_failures.clear()
    client = TestClient(app)
    token = client.post("/api/v2/devices/pair", json={"password": "open-sesame", "name": "Test"}).json()["token"]
    client.headers["Authorization"] = f"Bearer {token}"
    return client


@pytest.fixture
def written(monkeypatch):
    calls = []

    def create_event(title, start_at, end_at, description, weekly=False):
        calls.append(title)
        return f"uid-{len(calls)}"

    monkeypatch.setattr(calendar_service, "create_event", create_event)
    return calls


def test_accepting_a_ghost_writes_it_to_the_calendar_once(client, ship, written):
    first = client.post("/api/v2/blocks/20/accept")
    assert first.status_code == 200 and first.json()["status"] == "approved"
    again = client.post("/api/v2/blocks/20/accept")  # the offline queue resending
    assert again.status_code == 200 and written == ["Bravado Score: Score V1"]
    assert client.post("/api/v2/blocks/20/skip").status_code == 409


def test_skipping_a_ghost_hides_it(client, ship, written):
    assert client.post("/api/v2/blocks/20/skip").json()["status"] == "rejected"
    tuesday = client.get("/api/v2/navigation", params={"start": "2026-12-08", "days": 1}).json()["days"][0]
    assert tuesday["blocks"] == [] and written == []


def test_moving_a_ghost_keeps_its_length_and_refuses_clashes(client, ship):
    moved = client.patch("/api/v2/blocks/20", json={"start_at": local(MONDAY + timedelta(days=2), 10).isoformat()}).json()
    start, end = datetime.fromisoformat(moved["start_at"]), datetime.fromisoformat(moved["end_at"])
    assert end - start == timedelta(minutes=90) and start == local(MONDAY + timedelta(days=2), 10)
    clash = client.patch("/api/v2/blocks/20", json={"start_at": local(MONDAY, 12).isoformat()})
    assert clash.status_code == 409 and "BRX shift" in clash.json()["detail"]
    assert client.patch("/api/v2/blocks/20", json={"start_at": "2026-12-09T10:00:00"}).status_code == 422


def test_navigation_routes_need_a_device_and_check_input(client, ship):
    assert client.get("/api/v2/navigation", params={"days": 99}).status_code == 422
    assert client.get("/api/v2/events/999").status_code == 404
    assert client.get("/api/v2/events/11").json()["prep"]
    assert TestClient(app).get("/api/v2/navigation").status_code == 401
