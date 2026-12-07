"""Catch-up slice B: the evening wrap and Sunday planning."""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine

from app import bridge_plan, crew_life, evening, week_plan
from app.api import common
from app.api.v2 import devices
from app.main import app
from app.models import (AdminItem, CalendarEvent, CalendarRole, Commitment, CrewMember, Goal, Habit, HabitCheck, Invoice, KeyDate,
                        NotificationSettings, Person, Project, ProjectTask, ScheduleSettings)

ZONE = ZoneInfo("Australia/Melbourne")
SUNDAY = date(2026, 12, 13)
MONDAY = date(2026, 12, 14)
ON = {"day_job": "on", "creative": "on", "life": "on"}


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(crew_life, "local_today", lambda session: SUNDAY)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(NotificationSettings(timezone="Australia/Melbourne", quiet_hours="23:00-07:00"))
        session.add(ScheduleSettings())
        session.add(CalendarRole(calendar_name="BRX", role="day_job"))
        session.commit()
        yield session


def add(db, row):
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def at(day: date, hour: int) -> datetime:
    return datetime(day.year, day.month, day.day, hour, tzinfo=ZONE)


@pytest.fixture
def ship(db):
    album = add(db, Goal(title="Release the album", area="creative"))
    bravado = add(db, Project(title="Bravado Score", status="active", quest_active=True, priority="high"))
    jetlance = add(db, Project(title="JetLance", status="active", quest_active=True, priority="low", goal_id=album.id))
    add(db, ProjectTask(project_id=bravado.id, title="Score V1", status="in_progress"))
    add(db, ProjectTask(project_id=bravado.id, title="Final Mix"))
    add(db, ProjectTask(project_id=jetlance.id, title="Horse model"))
    return {"album": album, "bravado": bravado, "jetlance": jetlance}


# ---------------------------------------------------------------- the evening wrap

def test_week_being_planned():
    assert week_plan.week_start(SUNDAY) == MONDAY  # Sunday plans the week starting tomorrow
    assert week_plan.week_start(date(2026, 12, 16)) == MONDAY  # a Wednesday plans its own week
    assert week_plan.current_week(SUNDAY) == MONDAY - timedelta(days=7)


def test_evening_wrap_only_from_seven_and_until_not_tonight(db, ship):
    assert evening.wrap(db, at(SUNDAY, 14)) is None
    done = add(db, ProjectTask(project_id=ship["bravado"].id, title="Cue sheet", status="done",
                               updated_at=at(SUNDAY, 11).astimezone(timezone.utc)))
    habit = add(db, Habit(title="Stretch"))
    add(db, HabitCheck(habit_id=habit.id, done_on=SUNDAY))
    wrap = evening.wrap(db, at(SUNDAY, 20))
    titles = [row["title"] for row in wrap["done"]]
    assert f"Finished {done.title}" in titles and "Kept up Stretch" in titles and wrap["done_count"] == 2
    assert wrap["tomorrow"]["date"] == MONDAY.isoformat() and wrap["tomorrow"]["top"]["title"] == "Score V1"
    assert "Lights out" in wrap["wind_down"]
    evening.hide(db, at(SUNDAY, 20))
    assert evening.wrap(db, at(SUNDAY, 21)) is None
    assert evening.wrap(db, at(MONDAY, 20)) is not None  # back the next evening


def test_tomorrow_names_the_first_event(db, ship):
    add(db, CalendarEvent(external_key="e1", uid="e1", calendar_name="Home", title="Dentist",
                          start_at=at(MONDAY, 10).astimezone(timezone.utc), end_at=at(MONDAY, 11).astimezone(timezone.utc)))
    tomorrow = evening.tomorrow(db, MONDAY)
    assert tomorrow["first_event"]["title"] == "Dentist"


# ---------------------------------------------------------------- Sunday planning

def test_focus_goals_are_one_or_two_active_goals(db, ship):
    other = add(db, Goal(title="Get fit", area="health"))
    third = add(db, Goal(title="Learn piano", area="skills"))
    old = add(db, Goal(title="Old one", status="achieved"))
    with pytest.raises(ValueError):
        week_plan.save(db, MONDAY, [ship["album"].id, other.id, third.id])
    with pytest.raises(ValueError):
        week_plan.save(db, MONDAY, [old.id])
    row = week_plan.save(db, MONDAY, [ship["album"].id, ship["album"].id, other.id], energy=4)
    assert week_plan.plan_json(row, MONDAY)["focus_goal_ids"] == [ship["album"].id, other.id]
    with pytest.raises(ValueError):
        week_plan.save(db, MONDAY, energy=6)
    assert week_plan.save(db, MONDAY, clear_energy=True).energy is None


def test_this_weeks_focus_lifts_its_quests_on_the_bridge(db, ship):
    before = bridge_plan.top_three(db, {"tracks": ON, "quiet": False}, SUNDAY, at(SUNDAY, 14))
    horse = next(row for row in before if row["title"] == "Horse model")
    week_plan.save(db, week_plan.current_week(SUNDAY), [ship["album"].id])
    after = bridge_plan.top_three(db, {"tracks": ON, "quiet": False}, SUNDAY, at(SUNDAY, 14))
    lifted = next(row for row in after if row["title"] == "Horse model")
    assert lifted["score"] == horse["score"] + bridge_plan.FOCUS_BONUS
    assert lifted["why"].startswith("This week's focus: Release the album")
    # Next week's plan doesn't change this week.
    week_plan.save(db, MONDAY, [])
    assert next(row for row in bridge_plan.top_three(db, {"tracks": ON, "quiet": False}, SUNDAY, at(SUNDAY, 14))
                if row["title"] == "Horse model")["score"] == lifted["score"]


def test_look_back_has_wins_and_what_slipped(db, ship):
    add(db, ProjectTask(project_id=ship["bravado"].id, title="Send stems", due_date=SUNDAY - timedelta(days=2)))
    add(db, ProjectTask(project_id=ship["bravado"].id, title="Book studio", due_date=SUNDAY - timedelta(days=3), status="done",
                        updated_at=at(SUNDAY - timedelta(days=3), 12).astimezone(timezone.utc)))
    add(db, Commitment(title="Call Mum", for_date=SUNDAY - timedelta(days=1)))
    back = week_plan.look_back(db, SUNDAY, None)
    assert [row["title"] for row in back["slipped"]] == ["Send stems", "Call Mum"]
    assert back["wins"][0]["title"] == "Finished Book studio" and back["win_count"] == 1


def test_coming_up_gathers_the_week(db, ship):
    add(db, CalendarEvent(external_key="e1", uid="e1", calendar_name="Home", title="Gig",
                          start_at=at(MONDAY + timedelta(days=2), 19).astimezone(timezone.utc),
                          end_at=at(MONDAY + timedelta(days=2), 22).astimezone(timezone.utc)))
    add(db, CalendarEvent(external_key="e2", uid="e2", calendar_name="BRX", title="Work",
                          start_at=at(MONDAY, 9).astimezone(timezone.utc), end_at=at(MONDAY, 17).astimezone(timezone.utc)))
    add(db, ProjectTask(project_id=ship["bravado"].id, title="Deliver stems", due_date=MONDAY + timedelta(days=4)))
    tom = add(db, Person(name="Tom"))
    add(db, KeyDate(person_id=tom.id, kind="birthday", month=12, day=17, year=1986))
    add(db, KeyDate(person_id=tom.id, kind="birthday", month=3, day=1))  # not this week
    add(db, AdminItem(kind="renewal", title="Car rego", due=MONDAY + timedelta(days=1), cost_cents=85000))
    add(db, Invoice(project_id=ship["bravado"].id, title="Bravado deposit", amount_cents=150000, due_on=SUNDAY - timedelta(days=5)))
    rows = week_plan.coming_up(db, MONDAY)
    kinds = {row["kind"]: row for row in rows}
    assert set(kinds) == {"event", "deadline", "date", "bill", "invoice"}
    assert kinds["event"]["title"] == "Gig"  # the day job isn't listed
    assert kinds["date"]["title"] == "Tom's birthday" and kinds["date"]["detail"] == "Turning 40"
    assert kinds["bill"]["detail"] == "$850"
    assert kinds["invoice"]["detail"] == "Overdue: worth a chase" and kinds["invoice"]["date"] == MONDAY.isoformat()
    assert [row["date"] for row in rows] == sorted(row["date"] for row in rows)
    # Planning mid-week leaves out the days already gone.
    later = week_plan.coming_up(db, MONDAY, MONDAY + timedelta(days=4))
    assert {row["kind"] for row in later} == {"deadline", "invoice"}
    assert all(row["date"] >= (MONDAY + timedelta(days=4)).isoformat() for row in later)


# ---------------------------------------------------------------- the API

@pytest.fixture
def client(db, monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, common.session_dep, lambda: db)
    monkeypatch.setenv("APP_PASSWORD", "open-sesame")
    devices._pair_failures.clear()
    client = TestClient(app)
    token = client.post("/api/v2/devices/pair", json={"password": "open-sesame", "name": "Test"}).json()["token"]
    client.headers["Authorization"] = f"Bearer {token}"
    return client


def test_week_plan_api(client, db, ship):
    add(db, CrewMember(name="Nova", seat="navigator"))
    screen = client.get("/api/v2/week-plan").json()
    assert screen["week_start"] == MONDAY.isoformat() and screen["label"] == "Week of 14 December"
    assert screen["navigator"]["name"] == "Nova" and [goal["title"] for goal in screen["goals"]] == ["Release the album"]
    assert week_plan.bridge_line(db, SUNDAY)["offer"] is True
    assert client.put("/api/v2/week-plan", json={"week_start": SUNDAY.isoformat(), "energy": 3}).status_code == 422
    saved = client.put("/api/v2/week-plan", json={"week_start": MONDAY.isoformat(), "focus_goal_ids": [ship["album"].id], "energy": 3})
    assert saved.json()["focus_goal_ids"] == [ship["album"].id] and saved.json()["energy"] == 3
    locked = client.post(f"/api/v2/week-plan/{MONDAY.isoformat()}/lock").json()
    assert locked["locked_at"] and client.post(f"/api/v2/week-plan/{MONDAY.isoformat()}/lock").json()["locked_at"] == locked["locked_at"]
    line = week_plan.bridge_line(db, SUNDAY)
    assert line["offer"] is False and line["locked"] is True
    assert week_plan.bridge_line(db, MONDAY)["focus"] == ["Release the album"]
    assert client.post("/api/v2/evening/hide").json() == {"ok": True}
