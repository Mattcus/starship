"""Day types, segments and tracks: a table of example days and times, each with what the ship should think."""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine

from app import crew_life, day_context, now
from app.api import common
from app.api.v2 import devices
from app.main import app
from app.models import CalendarEvent, CalendarRole, NotificationSettings, Project, ProjectTask, ScheduleSettings

ZONE = ZoneInfo("Australia/Melbourne")
MON, WED, THU, SAT, SUN = (date(2026, 12, 7), date(2026, 12, 9), date(2026, 12, 10), date(2026, 12, 12), date(2026, 12, 13))


def at(day, hour, minute=0):
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=ZONE)


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(NotificationSettings(timezone="Australia/Melbourne", quiet_hours="23:00-07:00"))
        session.add(ScheduleSettings(commute_minutes=45))
        for name, role in (("BRX", "day_job"), ("Work Events", "project"), ("Family", "personal"), ("Bravado", "project")):
            session.add(CalendarRole(calendar_name=name, role=role))
        session.commit()
        yield session


def event(db, title, calendar, start, end, all_day=False):
    db.add(CalendarEvent(external_key=f"{title}-{start.isoformat()}", uid=f"{title}-{start.isoformat()}", calendar_name=calendar,
                         title=title, start_at=start.astimezone(timezone.utc), end_at=end.astimezone(timezone.utc), all_day=all_day))
    db.commit()


@pytest.fixture
def week(db):
    for day in (MON, THU):
        event(db, "Work (BRX)", "BRX", at(day, 9), at(day, 17, 30))
    event(db, "WFH (BRX)", "BRX", at(WED, 9), at(WED, 17, 30))
    # Thursday's shift is cancelled by an all-day marker, stored the way the calendar sync stores it.
    event(db, "Marcus Off Work", "Work Events", at(THU, 0), at(THU + timedelta(days=1), 0), all_day=True)
    event(db, "Lissy Birthday Party", "Family", at(SUN, 11), at(SUN, 14))
    event(db, "Bravado rehearsal", "Bravado", at(SAT, 18), at(SAT, 21))
    event(db, "Family Dinner", "Family", at(MON, 18, 30), at(MON, 19, 30))
    return db


CASES = [
    # moment, day type, segment, day job, creative, life
    (at(MON, 6, 30), "office", "sleep", "off", "off", "off"),
    (at(MON, 7, 30), "office", "morning", "off", "on", "on"),
    (at(MON, 8, 30), "office", "commute", "off", "on", "low"),
    (at(MON, 10), "office", "work", "on", "low", "low"),
    (at(MON, 12, 45), "office", "lunch", "low", "on", "on"),
    (at(MON, 17, 45), "office", "commute", "off", "on", "low"),
    (at(MON, 19), "office", "after_work", "off", "off", "boost"),   # family dinner beats anything flexible
    (at(MON, 20), "office", "after_work", "off", "on", "on"),
    (at(MON, 22, 30), "office", "wind_down", "off", "low", "on"),
    (at(MON, 23, 30), "office", "sleep", "off", "off", "off"),
    (at(WED, 8, 30), "wfh", "morning", "off", "on", "on"),          # no commute from home
    (at(WED, 15), "wfh", "work", "on", "low", "low"),
    (at(THU, 10), "day_off", "morning", "off", "boost", "on"),      # the off-work marker beats the shift
    (at(THU, 14), "day_off", "day", "off", "boost", "on"),
    (at(SAT, 10), "show", "morning", "off", "boost", "on"),
    (at(SUN, 15), "family", "day", "off", "low", "boost"),
]


@pytest.mark.parametrize("moment,day_type,segment,day_job,creative,life", CASES)
def test_example_days(week, moment, day_type, segment, day_job, creative, life):
    result = day_context.context(week, moment)
    assert result["day_type"]["key"] == day_type
    assert result["segment"]["key"] == segment
    assert result["tracks"] == {"day_job": day_job, "creative": creative, "life": life}


def test_quiet_hours_are_quiet(week):
    result = day_context.context(week, at(MON, 23, 30))
    assert result["quiet"] and set(result["tracks"].values()) == {"off"}


def test_segments_cover_the_whole_day_in_order(week):
    for day in (MON, WED, THU, SAT, SUN):
        segments = day_context.context(week, at(day, 12))["segments"]
        assert segments[0]["start"] == at(day, 0).astimezone(timezone.utc).isoformat()
        assert segments[-1]["end"] == at(day + timedelta(days=1), 0).astimezone(timezone.utc).isoformat()
        assert all(a["end"] == b["start"] for a, b in zip(segments, segments[1:]))


def test_an_override_wins_and_can_be_undone(week):
    day_context.set_override(week, MON, "day_off")
    result = day_context.context(week, at(MON, 10))
    assert result["day_type"] == {"key": "day_off", "label": "Day off", "source": "override", "reason": "You said: Not working today"}
    assert result["segment"]["key"] == "morning" and result["tracks"]["day_job"] == "off" and result["tracks"]["creative"] == "boost"
    assert next(row for row in result["overrides"] if row["key"] == "day_off")["active"]
    day_context.set_override(week, MON, None)
    assert day_context.context(week, at(MON, 10))["day_type"]["key"] == "office"


def test_low_energy_keeps_the_shift_but_quietens_creative_work(week):
    day_context.set_override(week, MON, "low_energy")
    result = day_context.context(week, at(MON, 20))
    assert result["day_type"]["key"] == "low_energy" and result["work_hours"] is not None
    assert result["tracks"]["creative"] == "low"


def test_sick_switches_almost_everything_off(week):
    day_context.set_override(week, MON, "sick")
    assert day_context.context(week, at(MON, 10))["tracks"] == {"day_job": "off", "creative": "off", "life": "low"}


def test_unknown_override_is_refused(week):
    with pytest.raises(ValueError):
        day_context.set_override(week, MON, "holiday_in_space")


def test_a_fixed_show_date_makes_a_show_day(db):
    project = Project(title="Bravado Score", status="active")
    db.add(project)
    db.commit()
    db.add(ProjectTask(project_id=project.id, title="Opening night", kind="fixed", due_date=SUN))
    db.commit()
    assert day_context.context(db, at(SUN, 10))["day_type"]["key"] == "show"


def test_now_card_respects_not_working_today(week, monkeypatch):
    monkeypatch.setattr(crew_life, "local_today", lambda session: MON)
    assert now.context(week, at(MON, 10).astimezone(timezone.utc))["mode"] == "work"
    day_context.set_override(week, MON, "day_off")
    assert now.context(week, at(MON, 10).astimezone(timezone.utc))["mode"] != "work"


def test_context_api_reads_and_overrides(week, monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, common.session_dep, lambda: week)
    monkeypatch.setenv("APP_PASSWORD", "open-sesame")
    monkeypatch.setattr(crew_life, "local_today", lambda session: MON)
    devices._pair_failures.clear()
    client = TestClient(app)
    assert client.get("/api/v2/context").status_code == 401
    token = client.post("/api/v2/devices/pair", json={"password": "open-sesame", "name": "Test phone"}).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/v2/context", headers=headers).json()["overrides"]
    changed = client.put("/api/v2/context/override", json={"day_type": "family", "for_date": MON.isoformat()}, headers=headers)
    assert changed.status_code == 200
    assert day_context.override_for(week, MON).day_type == "family"
    assert client.put("/api/v2/context/override", json={"day_type": "nope"}, headers=headers).status_code == 422
    client.put("/api/v2/context/override", json={"day_type": None, "for_date": MON.isoformat()}, headers=headers)
    assert day_context.override_for(week, MON) is None
    assert "context" in client.get("/api/v2/bridge", headers=headers).json()
    assert "context" in client.get("/api/v2/carousel", headers=headers).json()


def test_migration_0018_is_additive_and_keeps_settings(tmp_path):
    import importlib.util
    from pathlib import Path

    from alembic.operations import Operations
    from alembic.runtime.migration import MigrationContext
    from sqlalchemy import inspect, text

    path = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0018_day_overrides.py"
    spec = importlib.util.spec_from_file_location("m0018", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with engine.begin() as connection:
        connection.exec_driver_sql("CREATE TABLE schedulesettings (id INTEGER PRIMARY KEY, weekday_start VARCHAR NOT NULL)")
        connection.exec_driver_sql("INSERT INTO schedulesettings (id, weekday_start) VALUES (1, '08:30')")
    for _ in range(2):  # safe to run twice, e.g. after the server's own startup made them
        with engine.begin() as connection:
            with Operations.context(MigrationContext.configure(connection)):
                module.upgrade()
    assert "dayoverride" in inspect(engine).get_table_names()
    with engine.connect() as connection:
        assert connection.execute(text("SELECT weekday_start, commute_minutes FROM schedulesettings")).one() == ("08:30", 45)
