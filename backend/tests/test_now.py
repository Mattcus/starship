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
