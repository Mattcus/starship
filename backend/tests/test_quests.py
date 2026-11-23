"""Quests inside quests, missions and steps, and how the objective is chosen."""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine, select

from app import crew_life, quests, tools
from app.api import common
from app.main import app
from app.models import Goal, MissionStep, Project, ProjectTask

TODAY = date(2026, 11, 24)


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(crew_life, "local_today", lambda session: TODAY)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


@pytest.fixture
def client(db, monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, common.session_dep, lambda: db)
    monkeypatch.setitem(app.dependency_overrides, common.require_auth, lambda: None)
    return TestClient(app)


def add(db, row):
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def quest(db, title, **fields):
    return add(db, Project(title=title, status=fields.pop("status", "active"), **fields))


def mission(db, owner, title, **fields):
    return add(db, ProjectTask(project_id=owner.id, title=title, **fields))


def test_goals_become_main_quests_holding_their_projects_once(db):
    goal = add(db, Goal(title="Earn my living from creative work", tracks="monthly_income", target_value=6000))
    bravado = quest(db, "Bravado Score", priority="high", goal_id=goal.id)
    mission(db, bravado, "Score V1")
    quest(db, "Someday", priority="high", goal_id=None)
    quests.migrate(db)
    quests.migrate(db)
    main = db.exec(select(Project).where(Project.quest_type == "main")).all()
    assert [row.title for row in main] == ["Earn my living from creative work"]
    assert main[0].target_cents == 600000 and main[0].target_period == "monthly"
    db.refresh(bravado)
    assert bravado.parent_id == main[0].id and bravado.quest_active
    # Important work with nothing to do isn't made active.
    assert not db.exec(select(Project).where(Project.title == "Someday")).one().quest_active


def test_objective_skips_booked_dates_and_prefers_pinned_then_started_then_due(db):
    show = quest(db, "Georgy Girl", priority="high", quest_active=True)
    mission(db, show, "Opening Night", due_date=TODAY)
    learn = mission(db, show, "Learn lines")
    board = quests.board(db, TODAY)
    assert board["hero"]["title"] == "Learn lines"

    soon = mission(db, show, "Costume fitting", due_date=TODAY + timedelta(days=2))
    assert quests.board(db, TODAY)["hero"]["title"] == "Costume fitting"
    tools.update_project_task(db, learn.id, {"status": "in_progress"})
    assert quests.board(db, TODAY)["hero"]["title"] == "Costume fitting"
    show.pinned_task_id = learn.id
    add(db, show)
    hero = quests.board(db, TODAY)["hero"]
    assert hero["title"] == "Learn lines" and hero["pinned"]
    assert soon.id != hero["mission_id"]


def test_sub_quest_missions_count_towards_the_parent_and_nested_actives_merge(db):
    living = quest(db, "Earn a living", quest_type="main", quest_active=True)
    jetlance = quest(db, "JetLance", parent_id=living.id, quest_active=True)
    marketing = quest(db, "Marketing", parent_id=jetlance.id)
    mission(db, marketing, "Post the trailer", due_date=TODAY + timedelta(days=1))
    board = quests.board(db, TODAY)
    assert [row["title"] for row in board["quests"]] == ["Earn a living"]
    assert board["hero"]["quest_title"] == "Marketing"
    log = quests.Log(db)
    assert [row.title for row in log.path(marketing.id)] == ["Earn a living", "JetLance", "Marketing"]
    assert quests.would_loop(log, living.id, marketing.id) and not quests.would_loop(log, marketing.id, living.id)


def test_without_active_quests_every_quest_in_progress_counts(db):
    a = quest(db, "A", priority="low")
    b = quest(db, "B", priority="high")
    mission(db, a, "Low thing")
    mission(db, b, "High thing")
    board = quests.board(db, TODAY)
    assert not board["has_active"] and board["hero"]["title"] == "High thing"


def test_api_places_quests_logs_sessions_and_keeps_steps(client, db):
    parent = quest(db, "Earn a living", quest_type="main")
    child = quest(db, "JetLance")
    assert client.post(f"/api/quests/{child.id}/place", json={"parent_id": parent.id}).status_code == 200
    assert client.post(f"/api/quests/{parent.id}/place", json={"parent_id": child.id}).status_code == 422
    assert client.post(f"/api/quests/{child.id}/place", json={"quest_type": "boss"}).status_code == 422

    score = mission(db, child, "Score", kind="ongoing")
    logged = client.post(f"/api/project-tasks/{score.id}/session", json={"minutes": 90}).json()
    assert logged["logged_minutes"] == 90 and logged["status"] == "in_progress"

    step = client.post(f"/api/project-tasks/{score.id}/steps", json={"title": "Spot the cues"}).json()
    client.post(f"/api/project-tasks/{score.id}/steps", json={"title": "Write the theme"})
    assert [row["title"] for row in client.get(f"/api/projects/{child.id}/steps").json()] == ["Spot the cues", "Write the theme"]
    assert client.patch(f"/api/mission-steps/{step['id']}", json={"done": True}).json()["done"]

    client.post(f"/api/quests/{child.id}/active", json={"active": True})
    hero = client.get("/api/quests/board").json()["hero"]
    assert hero["title"] == "Score" and "1.5h so far" in hero["detail"] and hero["next_step"] == "Write the theme"
    assert client.post(f"/api/project-tasks/{score.id}/pin").json()["hero"]["pinned"]

    # Deleting a quest moves its sub-quests up a level and removes its missions' steps.
    inner = quest(db, "Trailer", parent_id=child.id)
    tools.delete_project(db, child.id)
    db.refresh(inner)
    assert inner.parent_id == parent.id
    assert not db.exec(select(MissionStep)).all()
