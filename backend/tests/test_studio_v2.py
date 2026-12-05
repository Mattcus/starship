"""Slice E: the Studio on the phone. Project detail, offline-safe editing, mission order, and the "nothing scheduled" card."""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine, select

from app import calendar_service, crew_life, planning, quests, studio, tools
from app.api import common
from app.api.v2 import devices
from app.main import app
from app.models import (CalendarRole, MissionStep, NotificationSettings, Project, ProjectTask, ProposedBlock, ScheduleSettings)

ZONE = ZoneInfo("Australia/Melbourne")
SUNDAY = date(2026, 12, 13)


def at(day: date, hour: int) -> datetime:
    return datetime(day.year, day.month, day.day, hour, tzinfo=ZONE).astimezone(timezone.utc)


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
def ship(db):
    project = Project(id=1, title="Bravado Score", status="active", quest_active=True, priority="high", deadline=date(2026, 12, 20),
                      category="Film score")
    db.add(project)
    for index, title in enumerate(["Score V1", "Final Mix", "Deliver stems"], start=1):
        db.add(ProjectTask(id=index, project_id=1, title=title))
    db.add(MissionStep(task_id=1, title="Spot the cues", position=1))
    db.add(MissionStep(task_id=1, title="Write the main theme", position=2))
    db.commit()
    return db


def test_project_detail_has_missions_steps_and_next_actions(ship):
    detail = studio.project_detail(ship, ship.get(Project, 1))
    assert [row["title"] for row in detail["missions"]] == ["Score V1", "Final Mix", "Deliver stems"]
    assert [step["title"] for step in detail["missions"][0]["steps"]] == ["Spot the cues", "Write the main theme"]
    assert detail["next_actions"][0] == {"mission_id": 1, "title": "Spot the cues", "mission": "Score V1", "due_date": None}
    assert {"label": "Category", "value": "Film score"} in detail["key_info"]
    assert detail["room"] == "studio" and detail["missions_open"] == 3


def test_reordering_sticks_everywhere_and_new_missions_join_the_end(ship):
    studio.order_missions(ship, ship.get(Project, 1), [3, 1])
    assert [task.title for task in tools.list_project_tasks(ship, 1)] == ["Deliver stems", "Score V1", "Final Mix"]
    studio.add_mission(ship, ship.get(Project, 1), "Cue sheet")
    assert tools.list_project_tasks(ship, 1)[-1].title == "Cue sheet"
    log = quests.Log(ship)
    assert [task.title for task in log.missions[1]][:2] == ["Deliver stems", "Score V1"]


def test_untouched_projects_keep_their_old_order(ship):
    ship.add(Project(id=2, title="JetLance", status="active"))
    ship.add(ProjectTask(id=10, project_id=2, title="First"))
    ship.add(ProjectTask(id=11, project_id=2, title="Second"))
    ship.commit()
    studio.add_mission(ship, ship.get(Project, 2), "Third")
    assert [task.title for task in tools.list_project_tasks(ship, 2)] == ["First", "Second", "Third"]


@pytest.fixture
def client(db, monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, common.session_dep, lambda: db)
    monkeypatch.setenv("APP_PASSWORD", "open-sesame")
    devices._pair_failures.clear()
    client = TestClient(app)
    token = client.post("/api/v2/devices/pair", json={"password": "open-sesame", "name": "Test"}).json()["token"]
    client.headers["Authorization"] = f"Bearer {token}"
    return client


def test_adds_from_the_offline_queue_are_saved_once(client, ship):
    first = client.post("/api/v2/projects/1/missions", json={"title": "Cue sheet", "client_id": "m-1", "due_date": "2026-12-15"})
    again = client.post("/api/v2/projects/1/missions", json={"title": "Cue sheet", "client_id": "m-1", "due_date": "2026-12-15"})
    assert first.status_code == 201 and first.json()["id"] == again.json()["id"] and first.json()["due_date"] == "2026-12-15"
    step = client.post("/api/v2/missions/1/steps", json={"title": "Orchestrate", "client_id": "s-1"}).json()
    assert client.post("/api/v2/missions/1/steps", json={"title": "Orchestrate", "client_id": "s-1"}).json()["id"] == step["id"]
    assert step["position"] == 3
    assert len(ship.exec(select(MissionStep).where(MissionStep.task_id == 1)).all()) == 3


def test_editing_and_ticking(client, ship):
    assert client.patch("/api/v2/missions/2", json={"title": "Final mix (stereo)", "due_date": "2026-12-18"}).json()["due_date"] == "2026-12-18"
    assert client.patch("/api/v2/missions/2", json={"clear_due_date": True}).json()["due_date"] is None
    assert client.patch("/api/v2/missions/2", json={"status": "sideways"}).status_code == 422
    step_id = ship.exec(select(MissionStep).where(MissionStep.title == "Spot the cues")).one().id
    assert client.patch(f"/api/v2/steps/{step_id}", json={"done": True}).json()["done"] is True
    assert ship.get(ProjectTask, 1).status == "in_progress"  # ticking a step starts the mission
    client.put("/api/v2/missions/1/steps/order", json={"ids": [step_id + 1, step_id]})
    detail = client.get("/api/v2/projects/1").json()
    assert [step["title"] for step in detail["missions"][0]["steps"]] == ["Write the main theme", "Spot the cues"]
    ordered = client.put("/api/v2/projects/1/missions/order", json={"ids": [2, 1, 3]}).json()
    assert [row["id"] for row in ordered["missions"]] == [2, 1, 3]
    assert client.get("/api/v2/projects/99").status_code == 404


def test_nothing_scheduled_on_a_day_off(ship, monkeypatch):
    now = at(SUNDAY, 10)
    card = studio.nothing_scheduled(ship, now)
    assert card and card["quest"] == "Bravado Score" and "Why not work on Bravado Score?" in card["message"]
    # A studio block booked for later today means there's no need to ask.
    ship.add(ProposedBlock(title="Bravado Score: Score V1", project_id=1, status="approved", start_at=at(SUNDAY, 15), end_at=at(SUNDAY, 16)))
    ship.commit()
    assert studio.nothing_scheduled(ship, now) is None


def test_nothing_scheduled_stays_quiet_at_night(ship):
    assert studio.nothing_scheduled(ship, at(SUNDAY, 23) + timedelta(minutes=30)) is None


def test_planner_follows_marcus_order_for_undated_missions(ship):
    studio.order_missions(ship, ship.get(Project, 1), [3, 2, 1])
    result = planning.plan_week(ship, now=at(SUNDAY, 8))
    assert result["blocks"][0]["title"] == "Bravado Score: Deliver stems"


def test_migration_0021_adds_columns_and_keeps_missions(tmp_path):
    import importlib.util
    from pathlib import Path

    from alembic.operations import Operations
    from alembic.runtime.migration import MigrationContext

    path = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0021_mission_order.py"
    spec = importlib.util.spec_from_file_location("m0021", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with engine.begin() as connection:
        connection.exec_driver_sql("CREATE TABLE projecttask (id INTEGER PRIMARY KEY, title VARCHAR NOT NULL)")
        connection.exec_driver_sql("CREATE TABLE missionstep (id INTEGER PRIMARY KEY, title VARCHAR NOT NULL)")
        connection.exec_driver_sql("INSERT INTO projecttask (title) VALUES ('keep me')")
    for _ in range(2):
        with engine.begin() as connection:
            with Operations.context(MigrationContext.configure(connection)):
                module.upgrade()
    with engine.connect() as connection:
        assert connection.exec_driver_sql("SELECT title, position, client_id FROM projecttask").one() == ("keep me", 0, "")
