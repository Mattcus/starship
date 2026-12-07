"""Slice B: the Bridge's top three, up next, morning brief and the quick-capture inbox."""
import json
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine, select

from app import bridge_plan, crew_life
from app.api import common
from app.api.v2 import devices
from app.main import app
from app.models import (CalendarRole, Commitment, DailyBriefing, InboxItem, NotificationSettings, Project, ProjectTask,
                        ScheduleSettings, SuggestionFeedback)

ZONE = ZoneInfo("Australia/Melbourne")
SUNDAY = date(2026, 12, 13)

ON = {"day_job": "on", "creative": "on", "life": "on"}
DAY_OFF = {"day_job": "off", "creative": "boost", "life": "on"}
AT_WORK = {"day_job": "on", "creative": "low", "life": "low"}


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


@pytest.fixture
def ship(db):
    bravado = add(db, Project(title="Bravado Score", status="active", quest_active=True, priority="high"))
    add(db, ProjectTask(project_id=bravado.id, title="Score V1", status="in_progress"))
    add(db, ProjectTask(project_id=bravado.id, title="Final Mix"))
    add(db, ProjectTask(project_id=bravado.id, title="Deliver stems"))
    brx = add(db, Project(title="BRX", status="active", is_day_job=True))
    add(db, ProjectTask(project_id=brx.id, title="Quarterly report"))
    add(db, Commitment(title="Ring the plumber", for_date=SUNDAY))
    return bravado


def moment(hour=14):
    return datetime(SUNDAY.year, SUNDAY.month, SUNDAY.day, hour, tzinfo=ZONE)


def test_top_three_on_a_day_off_has_no_day_job_work(db, ship):
    top = bridge_plan.top_three(db, {"tracks": DAY_OFF, "quiet": False}, SUNDAY, moment())
    assert len(top) == 3
    assert all(row["kind"] != "day_job" for row in top)
    assert top[0]["title"] == "Score V1"


def test_top_three_at_work_puts_the_day_job_first(db, ship):
    top = bridge_plan.top_three(db, {"tracks": AT_WORK, "quiet": False}, SUNDAY, moment())
    assert top[0]["kind"] == "day_job" and top[0]["title"] == "Quarterly report"


def test_quiet_hours_suggest_nothing(db, ship):
    assert bridge_plan.top_three(db, {"tracks": ON, "quiet": True}, SUNDAY, moment()) == []


def test_never_three_of_one_kind_when_there_is_something_else(db, ship):
    top = bridge_plan.top_three(db, {"tracks": DAY_OFF, "quiet": False}, SUNDAY, moment())
    assert sum(row["kind"] == "mission" for row in top) <= 2
    assert any(row["kind"] == "commitment" for row in top)


def test_skipping_hides_it_and_sinks_its_kind(db, ship):
    before = bridge_plan.top_three(db, {"tracks": ON, "quiet": False}, SUNDAY, moment())
    commitment = next(row for row in before if row["kind"] == "commitment")
    bridge_plan.record(db, commitment["key"], "commitment", "skip", SUNDAY)
    after = bridge_plan.top_three(db, {"tracks": ON, "quiet": False}, SUNDAY, moment())
    assert commitment["key"] not in {row["key"] for row in after}
    assert bridge_plan._feedback(db, moment())["commitment"] < 0


def test_doing_things_lifts_their_kind(db, ship):
    for index in range(3):
        bridge_plan.record(db, f"mission-x{index}", "mission", "done", SUNDAY)
    assert bridge_plan._feedback(db, moment())["mission"] > 0


@pytest.mark.parametrize("text,room,project", [
    ("Send Bravado cue list to Dan", "studio", True),
    ("Pay the water bill $84", "vault", False),
    ("Email the festival about the deadline", "shuttle", False),
    ("Buy milk", "kitchen", False),
    ("a melody idea for the chorus", "", False),
])
def test_capture_guesses_a_room(db, ship, text, room, project):
    item = bridge_plan.capture(db, text)
    assert item.room == room and item.status == "open"
    assert (item.project_id == ship.id) is project


def test_capture_is_saved_once_even_if_the_phone_resends_it(db):
    first = bridge_plan.capture(db, "Buy strings", client_id="abc-123")
    again = bridge_plan.capture(db, "Buy strings", client_id="abc-123")
    assert first.id == again.id
    assert len(db.exec(select(InboxItem)).all()) == 1


def test_inbox_item_becomes_a_mission(db, ship):
    item = bridge_plan.capture(db, "Try a harp in the cue")
    task = bridge_plan.make_mission(db, item, ship.id)
    assert task.project_id == ship.id and task.title == "Try a harp in the cue"
    assert item.status == "filed" and item.task_id == task.id and item.room == "studio"


def test_morning_brief_reads_todays_briefing(db):
    add(db, DailyBriefing(date_key=SUNDAY.isoformat(), timezone="Australia/Melbourne", content=json.dumps({
        "summary": "2 active projects", "crew_notes": [{"speaker": "Eleanor", "message": "Score first."}],
        "events": [{"title": "Swim", "start_at": "2026-12-13T10:00:00+11:00", "local_date": SUNDAY.isoformat()},
                   {"title": "Tomorrow thing", "start_at": "2026-12-14T10:00:00+11:00", "local_date": "2026-12-14"}]})))
    brief = bridge_plan.morning_brief(db, SUNDAY)
    assert brief["summary"] == "2 active projects" and brief["crew_notes"][0]["speaker"] == "Eleanor"
    assert [event["title"] for event in brief["events_today"]] == ["Swim"]
    assert bridge_plan.morning_brief(db, SUNDAY + timedelta(days=1)) is None


@pytest.fixture
def client(db, monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, common.session_dep, lambda: db)
    monkeypatch.setenv("APP_PASSWORD", "open-sesame")
    devices._pair_failures.clear()
    client = TestClient(app)
    token = client.post("/api/v2/devices/pair", json={"password": "open-sesame", "name": "Test"}).json()["token"]
    client.headers["Authorization"] = f"Bearer {token}"
    return client


def test_inbox_api_round_trip(client, db, ship):
    made = client.post("/api/v2/inbox", json={"text": "Buy rosin", "client_id": "c1"})
    assert made.status_code == 201 and made.json()["room"] == "kitchen"
    assert client.post("/api/v2/inbox", json={"text": "Buy rosin", "client_id": "c1"}).json()["id"] == made.json()["id"]
    item_id = made.json()["id"]
    assert client.patch(f"/api/v2/inbox/{item_id}", json={"room": "studio"}).json()["status"] == "filed"
    assert client.patch(f"/api/v2/inbox/{item_id}", json={"room": "moon"}).status_code == 422
    other = client.post("/api/v2/inbox", json={"text": "Idea: a ticking clock motif"}).json()
    as_mission = client.post(f"/api/v2/inbox/{other['id']}/mission", json={"project_id": ship.id}).json()
    assert as_mission["status"] == "filed" and as_mission["task_id"]
    bridge = client.get("/api/v2/bridge").json()
    assert {"top_three", "up_next", "brief", "inbox", "inbox_open", "projects"} <= set(bridge)


def test_answering_done_does_the_thing(client, db, ship):
    task = db.exec(select(ProjectTask).where(ProjectTask.title == "Final Mix")).one()
    commitment = db.exec(select(Commitment)).one()
    client.post("/api/v2/suggestions/answer", json={"key": f"mission-{task.id}", "kind": "mission", "response": "done", "mission_id": task.id})
    client.post("/api/v2/suggestions/answer", json={"key": f"commitment-{commitment.id}", "kind": "commitment", "response": "done",
                                                    "commitment_id": commitment.id})
    db.refresh(task)
    db.refresh(commitment)
    assert task.status == "done" and commitment.status == "done"
    assert client.post("/api/v2/suggestions/answer", json={"key": "x", "kind": "mission", "response": "maybe"}).status_code == 422
    assert len(db.exec(select(SuggestionFeedback)).all()) == 2


def test_migration_0019_adds_the_tables_and_is_safe_to_repeat(tmp_path):
    import importlib.util
    from pathlib import Path

    from alembic.operations import Operations
    from alembic.runtime.migration import MigrationContext
    from sqlalchemy import inspect

    path = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0019_inbox_and_feedback.py"
    spec = importlib.util.spec_from_file_location("m0019", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with engine.begin() as connection:
        connection.exec_driver_sql("CREATE TABLE project (id INTEGER PRIMARY KEY, title VARCHAR NOT NULL)")
        connection.exec_driver_sql("CREATE TABLE projecttask (id INTEGER PRIMARY KEY, title VARCHAR NOT NULL)")
        connection.exec_driver_sql("INSERT INTO project (title) VALUES ('Keep me')")
    for _ in range(2):
        with engine.begin() as connection:
            with Operations.context(MigrationContext.configure(connection)):
                module.upgrade()
    assert {"inboxitem", "suggestionfeedback", "project"} <= set(inspect(engine).get_table_names())
    with engine.connect() as connection:
        assert connection.exec_driver_sql("SELECT title FROM project").scalar() == "Keep me"


# ---------------------------------------------------------------- catch-up A: why am I seeing this, and "not relevant"

OFFICE = {"tracks": AT_WORK, "quiet": False, "day_type": {"key": "office", "label": "Office day"}}
DAY_OFF_CONTEXT = {"tracks": DAY_OFF, "quiet": False, "day_type": {"key": "day_off", "label": "Day off"}}


def test_each_suggestion_says_why_its_there(db, ship):
    top = bridge_plan.top_three(db, DAY_OFF_CONTEXT, SUNDAY, moment())
    hero = top[0]
    assert hero["why"].startswith("Day off: creative work boosted") and "hero quest" in hero["why"]
    commitment = next(row for row in top if row["kind"] == "commitment")
    assert commitment["why"] == "Day off · you said you'd do it today"
    at_work = bridge_plan.top_three(db, OFFICE, SUNDAY, moment())
    assert next(row for row in at_work if row["kind"] == "commitment")["why"].startswith("Office day: life things turned down")
    for index in range(3):
        bridge_plan.record(db, f"mission-x{index}", "mission", "done", SUNDAY)
    assert "you usually do these" in bridge_plan.top_three(db, DAY_OFF_CONTEXT, SUNDAY, moment())[0]["why"]


def test_three_not_relevant_quietens_that_kind_on_that_kind_of_day(db, ship):
    for index in range(2):
        assert bridge_plan.record(db, f"commitment-9{index}", "commitment", "not_relevant", SUNDAY, "office") is None
    quiet = bridge_plan.record(db, "commitment-99", "commitment", "not_relevant", SUNDAY, "office")
    assert quiet["label"] == "Things you said you'd do on office days"
    assert all(row["kind"] != "commitment" for row in bridge_plan.top_three(db, OFFICE, SUNDAY, moment()))
    # Only on office days: a day off still has it.
    assert any(row["kind"] == "commitment" for row in bridge_plan.top_three(db, DAY_OFF_CONTEXT, SUNDAY, moment()))
    # Bring it back: it shows again, and it takes three fresh "not relevant" to quieten it again.
    bridge_plan.unmute(db, "commitment:office")
    assert bridge_plan.mutes(db) == [] and bridge_plan.muted(db, "office") == set()
    assert bridge_plan.record(db, "commitment-98", "commitment", "not_relevant", SUNDAY, "office") is None


def test_warnings_are_never_quietened(db, ship):
    for index in range(4):
        assert bridge_plan.record(db, f"suggestion-w{index}", "warning", "not_relevant", SUNDAY, "office") is None
    assert bridge_plan.mutes(db) == []


def test_not_relevant_hides_it_for_a_week_and_sinks_its_kind(db, ship):
    bridge_plan.record(db, "commitment-1", "commitment", "not_relevant", SUNDAY, "office")
    assert bridge_plan._held(db, "commitment-1", SUNDAY + timedelta(days=6))
    assert not bridge_plan._held(db, "commitment-1", SUNDAY + timedelta(days=7))
    assert bridge_plan._feedback(db, moment())["commitment"] < 0


def test_quietened_api(client, db, ship):
    commitment = db.exec(select(Commitment)).one()
    for _ in range(3):
        answer = client.post("/api/v2/suggestions/answer", json={"key": f"commitment-{commitment.id}", "kind": "commitment",
                                                                 "response": "not_relevant"}).json()
    assert answer["quietened"]["kind"] == "commitment"
    [row] = client.get("/api/v2/suggestions/quietened").json()
    assert client.delete(f"/api/v2/suggestions/quietened/{row['key']}").json() == []
    assert client.delete(f"/api/v2/suggestions/quietened/{row['key']}").status_code == 404
    bridge = client.get("/api/v2/bridge").json()
    assert all("why" in row for row in bridge["top_three"])
