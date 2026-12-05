"""Slice F: habits, routines and search on the phone. Rules only; every write safe to resend."""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine, select

from app import calendar_service, crew_life, habits
from app.api import common
from app.api.v2 import devices
from app.main import app
from app.models import (CalendarEvent, CalendarRole, Habit, HabitCheck, NotificationSettings, Project, ProjectTask,
                        ScheduleSettings)

ZONE = ZoneInfo("Australia/Melbourne")
SUNDAY = date(2026, 12, 13)


def at(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=ZONE).astimezone(timezone.utc)


def days(*offsets: int) -> set[date]:
    return {SUNDAY - timedelta(days=offset) for offset in offsets}


# ---------------------------------------------------------------- pure rules

def test_daily_streak_counts_yesterday_until_today_is_done():
    assert habits.streak("daily", days(1, 2, 3), SUNDAY) == 3
    assert habits.streak("daily", days(0, 1, 2, 3), SUNDAY) == 4
    assert habits.streak("daily", days(2, 3), SUNDAY) == 0


def test_weekday_streak_skips_weekends():
    friday, thursday = SUNDAY - timedelta(days=2), SUNDAY - timedelta(days=3)
    assert habits.streak("weekdays", {friday, thursday}, SUNDAY) == 2  # a Sunday doesn't break it
    assert not habits.is_due("weekdays", set(), SUNDAY)
    assert habits.is_due("weekdays", set(), SUNDAY + timedelta(days=1))


def test_x_per_week_counts_whole_weeks():
    this_week = {SUNDAY - timedelta(days=1), SUNDAY - timedelta(days=3)}  # Sat, Thu
    last_week = {SUNDAY - timedelta(days=8), SUNDAY - timedelta(days=10), SUNDAY - timedelta(days=12)}
    assert habits.is_due("x_per_week:3", this_week, SUNDAY)
    assert not habits.is_due("x_per_week:2", this_week, SUNDAY)
    assert habits.streak("x_per_week:3", this_week | last_week, SUNDAY) == 1  # this week isn't met yet
    assert habits.streak("x_per_week:2", this_week | last_week, SUNDAY) == 2


def test_slots_fit_the_part_of_the_day():
    assert habits.fits("any", "midday") and habits.fits("evening", "wind_down")
    assert not habits.fits("wind_down", "evening") and not habits.fits("morning", None)
    assert habits.valid_cadence("x_per_week:3") and not habits.valid_cadence("x_per_week:9")


# ---------------------------------------------------------------- routes

@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(crew_life, "local_today", lambda session: SUNDAY)
    monkeypatch.setattr(calendar_service, "working_hours", lambda: {"timezone": "Australia/Melbourne", "start": "09:00", "end": "21:00"})
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(NotificationSettings(timezone="Australia/Melbourne", quiet_hours="23:00-07:00"))
        session.add(ScheduleSettings())
        session.add(CalendarRole(calendar_name="BRX", role="day_job"))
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


def test_add_and_tick_are_safe_to_resend(client, db):
    body = {"title": "Stretch", "cadence": "daily", "time_segment": "morning", "client_id": "h-1"}
    first = client.post("/api/v2/habits", json=body)
    assert first.status_code == 201 and client.post("/api/v2/habits", json=body).json()["id"] == first.json()["id"]
    habit_id = first.json()["id"]
    for _ in range(2):
        ticked = client.put(f"/api/v2/habits/{habit_id}/days/{SUNDAY}", json={"done": True}).json()
    assert ticked["done_today"] and ticked["streak"] == 1 and ticked["week"][-1] is True
    assert len(db.exec(select(HabitCheck)).all()) == 1
    client.put(f"/api/v2/habits/{habit_id}/days/{SUNDAY - timedelta(days=1)}", json={"done": True})
    assert db.get(Habit, habit_id).best_streak == 2
    unticked = client.put(f"/api/v2/habits/{habit_id}/days/{SUNDAY}", json={"done": False}).json()
    assert not unticked["done_today"] and unticked["streak"] == 1  # yesterday still counts
    assert client.post("/api/v2/habits", json={"title": "Bad", "cadence": "hourly"}).status_code == 422


def test_routines_keep_their_steps_and_log_a_run(client):
    body = {"title": "Wind-down", "time_segment": "wind_down", "client_id": "r-1",
            "steps": [{"title": "Phone on charge", "minutes": 2}, {"title": "Read", "minutes": 20}]}
    routine = client.post("/api/v2/routines", json=body).json()
    assert routine["minutes"] == 22 and [step["title"] for step in routine["steps"]] == ["Phone on charge", "Read"]
    edited = client.patch(f"/api/v2/routines/{routine['id']}", json={"steps": [{"title": "Read", "minutes": 25}]}).json()
    assert edited["minutes"] == 25
    done = client.put(f"/api/v2/routines/{routine['id']}/days/{SUNDAY}", json={"done": True, "minutes": 27}).json()
    assert done["done_today"] and done["streak"] == 1 and not done["due_today"]


def test_the_bridge_shows_what_fits_now(db):
    morning = habits.add_habit(db, "Stretch", time_segment="morning")
    habits.add_habit(db, "Journal", time_segment="evening")
    habits.add_routine(db, "Morning", [{"title": "Water", "minutes": 1}], time_segment="morning")
    now = habits.for_bridge(db, at(SUNDAY, 8))
    assert now["slot"] == "morning" and [row["title"] for row in now["habits"]] == ["Stretch"]
    assert now["later_today"] == 1 and now["routine"]["title"] == "Morning"
    habits.set_habit_day(db, morning, SUNDAY, True)
    assert habits.for_bridge(db, at(SUNDAY, 8))["habits"][0]["done_today"]  # a tick stays visible
    assert habits.for_bridge(db, at(SUNDAY, 23, 30))["habits"] == []  # quiet hours: nothing


def test_search_groups_results_with_where_to_open_them(client, db):
    db.add(Project(id=1, title="Bravado Score", status="active"))
    db.add(ProjectTask(id=5, project_id=1, title="Bravado cue sheet"))
    db.add(CalendarEvent(external_key="k1", uid="u1", title="Bravado screening", start_at=at(SUNDAY, 19), end_at=at(SUNDAY, 21)))
    db.commit()
    habits.add_habit(db, "Bravado practice")
    found = client.get("/api/v2/search", params={"q": "bravado"}).json()
    groups = {group["key"]: group["results"] for group in found["groups"]}
    assert groups["project"][0]["route"] == "project:1"
    assert groups["task"][0]["route"] == "project:1"
    assert groups["event"][0]["route"].startswith("event:") and "Sun 13 Dec 2026" in groups["event"][0]["detail"]
    assert groups["habit"][0]["route"] == "habits"
    assert client.get("/api/v2/search", params={"q": "b"}).json()["groups"] == []


def test_migration_0022_makes_the_tables_once(tmp_path):
    import importlib.util
    from pathlib import Path

    from alembic.operations import Operations
    from alembic.runtime.migration import MigrationContext

    path = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0022_habits_routines.py"
    spec = importlib.util.spec_from_file_location("m0022", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    for _ in range(2):
        with engine.begin() as connection:
            with Operations.context(MigrationContext.configure(connection)):
                module.upgrade()
    with Session(engine) as session:
        session.add(Habit(title="Stretch"))
        session.commit()
        assert session.exec(select(Habit)).one().cadence == "daily"
