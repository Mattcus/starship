"""Right now: work, events, free time and rest from the calendar; the day job quest; suggestions checked against free time."""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine

from app import crew_life, now, quests, suggestions
from app.models import CalendarEvent, CalendarRole, MissionStep, NotificationSettings, Project, ProjectTask, ScheduleSettings

ZONE = ZoneInfo("Australia/Melbourne")
TODAY = date(2026, 11, 26)  # a Thursday


def at(hour, minute=0, day=TODAY):
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=ZONE)


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(crew_life, "local_today", lambda session: TODAY)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(NotificationSettings(timezone="Australia/Melbourne", quiet_hours="22:30-08:00"))
        session.add(ScheduleSettings(weekday_start="09:00", weekday_end="22:00", weekends=True, daily_focus_minutes=240))
        session.add(CalendarRole(calendar_name="BRX", role="day_job"))
        session.add(CalendarRole(calendar_name="Home", role="personal"))
        session.commit()
        yield session


def add(db, row):
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def event(db, title, calendar, start, end):
    return add(db, CalendarEvent(external_key=f"{title}-{start}", uid=title, calendar_name=calendar, title=title,
                                 start_at=start.astimezone(timezone.utc), end_at=end.astimezone(timezone.utc)))


@pytest.fixture
def week(db):
    quests.ensure_day_job_quest(db)
    bravado = add(db, Project(title="Bravado Score", status="active", quest_active=True, priority="high", deadline=TODAY + timedelta(days=12)))
    score = add(db, ProjectTask(project_id=bravado.id, title="Score V1", status="in_progress", estimate_minutes=240))
    add(db, MissionStep(task_id=score.id, title="Spot the cues in reel 3", position=1))
    add(db, ProjectTask(project_id=bravado.id, title="Final Mix", estimate_minutes=180))
    event(db, "Work (BRX)", "BRX", at(9), at(17, 30))
    event(db, "Audition SOHO", "Home", at(18), at(19))
    return bravado


def test_the_day_job_gets_a_quest_of_its_own_and_stays_out_of_the_objective(db, week):
    brx = db.exec(quests.select(Project).where(Project.is_day_job.is_(True))).one()
    assert brx.title == "BRX"
    add(db, ProjectTask(project_id=brx.id, title="Quarterly report"))
    board = quests.board(db, TODAY)
    assert board["hero"]["title"] == "Score V1"
    assert all(row["quest"] != "BRX" for row in quests.next_missions(db, TODAY, limit=5))


def test_at_work_shows_work_with_the_next_step_in_between(db, week):
    found = now.context(db, at(11).astimezone(timezone.utc))
    assert found["mode"] == "work" and found["headline"] == "At work · until 5:30 pm"
    assert found["primary"]["title"] == "Work" and found["primary"]["quest"] == "BRX"
    assert found["secondary"]["label"] == "In between" and found["secondary"]["title"] == "Spot the cues in reel 3"

    brx = db.get(Project, found["day_job_quest_id"])
    add(db, ProjectTask(project_id=brx.id, title="Quarterly report"))
    assert now.context(db, at(11).astimezone(timezone.utc))["primary"]["title"] == "Quarterly report"


def test_events_free_time_and_rest(db, week):
    soon = now.context(db, at(17, 45).astimezone(timezone.utc))
    assert soon["mode"] == "soon" and soon["headline"] == "Audition SOHO in 15 min"
    during = now.context(db, at(18, 20).astimezone(timezone.utc))
    assert during["mode"] == "event" and during["secondary"]["title"] == "Score V1"
    free = now.context(db, at(19, 30).astimezone(timezone.utc))
    assert free["mode"] == "free" and free["primary"]["title"] == "Score V1" and free["secondary"]["title"] == "Final Mix"
    late = now.context(db, at(23).astimezone(timezone.utc))
    assert late["mode"] == "rest" and late["headline"] == "Done for today" and late["secondary"]["label"] == "First thing"
    early = now.context(db, at(6, 30).astimezone(timezone.utc))
    assert early["headline"] == "Not started yet" and early["secondary"]["title"] == "Today starts with Work (BRX) at 9 am"


def test_a_short_gap_gets_the_next_step_not_the_whole_mission(db, week):
    event(db, "Dinner", "Home", at(20), at(21))
    found = now.context(db, at(19, 30).astimezone(timezone.utc))
    assert found["mode"] == "free" and found["primary"]["title"] == "Spot the cues in reel 3"


def test_suggest_activating_a_quest_only_when_there_is_time(db, week):
    film = add(db, Project(title="Short film", status="active", deadline=TODAY + timedelta(days=10)))
    add(db, ProjectTask(project_id=film.id, title="Temp score", estimate_minutes=180))
    found = suggestions.build(db, at(8).astimezone(timezone.utc))
    activate = next(item for item in found if item["kind"] == "activate")
    assert activate["title"] == "Make Short film active?" and "enough alongside Bravado Score" in activate["body"]

    # Now make the short film big and soon: it won't fit next to Bravado, so it's a warning, not a nudge.
    for index in range(12):
        add(db, ProjectTask(project_id=film.id, title=f"Cue {index}", estimate_minutes=240))
    film.deadline = TODAY + timedelta(days=5)
    db.add(film)
    db.commit()
    found = suggestions.build(db, at(8).astimezone(timezone.utc))
    assert not any(item["kind"] == "activate" for item in found)
    assert any(item["key"].startswith("clash-") for item in found)


def test_warn_when_the_active_quest_needs_more_time_than_there_is(db, week):
    for index in range(20):
        add(db, ProjectTask(project_id=week.id, title=f"Cue {index}", estimate_minutes=240))
    found = suggestions.build(db, at(8).astimezone(timezone.utc))
    assert found[0]["key"].startswith("overloaded-") and "Bravado Score" in found[0]["title"]


def test_finished_quests_and_not_now(db, week):
    add(db, Project(title="Georgy Girl", status="active", deadline=TODAY - timedelta(days=5)))
    found = suggestions.build(db, at(8).astimezone(timezone.utc))
    finish = next(item for item in found if item["title"] == "Is Georgy Girl finished?")
    suggestions.later(db, finish["key"])
    assert not any(item["key"] == finish["key"] for item in suggestions.build(db, at(8).astimezone(timezone.utc)))


def test_routines_count_as_busy_but_stay_quiet_and_give_way(db, week):
    db.add(CalendarRole(calendar_name="Routine", role="routine"))
    db.commit()
    event(db, "Dinner", "Routine", at(19, 30), at(20, 30))
    event(db, "Shower", "Routine", at(7, 0, TODAY + timedelta(days=1)), at(7, 20, TODAY + timedelta(days=1)))
    event(db, "Lunch", "Routine", at(12, 30), at(13, 0))

    # Dinner ends a stretch of free time, but isn't announced as "in 15 min".
    before = now.context(db, at(19, 20).astimezone(timezone.utc))
    assert before["mode"] == "free" and before["headline"].startswith("Free until 7:30 pm")
    during = now.context(db, at(19, 45).astimezone(timezone.utc))
    assert during["mode"] == "routine" and during["headline"] == "Dinner · until 8:30 pm" and during["primary"]["label"] == "After dinner"
    # A routine overlapping something real gives way: lunch during work is still work.
    assert now.context(db, at(12, 40).astimezone(timezone.utc))["mode"] == "work"
    # "First thing tomorrow" skips the shower.
    assert "Shower" not in now.context(db, at(23).astimezone(timezone.utc))["secondary"]["title"]

    from app import schedule
    classifier = schedule.Classifier(db)
    dinner = db.exec(schedule.select(CalendarEvent).where(CalendarEvent.title == "Dinner")).one()
    assert classifier.blocks_time(dinner) and classifier.project_id(dinner) is None


def test_chosen_calendars_replace_the_env_list(db, client_factory=None):
    import json
    from app import calendar_service
    assert calendar_service.chosen_read_setting(db) is None
    settings = db.get(ScheduleSettings, 1)
    settings.read_calendars = json.dumps(["BRX", "Routine"])
    db.add(settings)
    db.commit()
    assert calendar_service.chosen_read_setting(db) == "BRX, Routine"


def test_calendar_picker_routes(db, monkeypatch):
    from fastapi.testclient import TestClient
    from app import calendar_service
    from app.api import common
    from app.main import app
    monkeypatch.setitem(app.dependency_overrides, common.session_dep, lambda: db)
    monkeypatch.setitem(app.dependency_overrides, common.require_auth, lambda: None)
    monkeypatch.setattr(calendar_service, "available_calendars", lambda: {"names": ["BRX", "Home", "Routine", "STARSHIP"], "write": "STARSHIP"})
    monkeypatch.setattr(calendar_service, "configuration", lambda: {"read_calendar_names": "BRX, Home", "write_calendar_name": "STARSHIP"})
    synced = []

    async def fake_sync(session, start=None, end=None):
        synced.append(calendar_service.chosen_read_setting(session))
        return {"ok": True, "events": 3}
    monkeypatch.setattr(calendar_service, "sync_cached_calendar", fake_sync)
    client = TestClient(app)
    listed = {row["name"]: row["reading"] for row in client.get("/api/schedule/calendar-sources").json()["calendars"]}
    assert listed == {"BRX": True, "Home": True, "Routine": False, "STARSHIP": True}
    assert client.put("/api/schedule/calendar-sources", json={"reading": []}).status_code == 422
    saved = client.put("/api/schedule/calendar-sources", json={"reading": ["BRX", "Home", "Routine"]}).json()
    assert saved["events"] == 3 and synced == ["BRX, Home, Routine"]
    assert client.put("/api/schedule/calendars/Routine", json={"role": "routine", "project_id": None}).status_code == 200
