"""Slice C: crew chat on the phone. Claude is never called here; send_message is replaced with a stand-in."""
import json
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine, select

from app import crew_chat, crew_life, crew_view, notifications, team_chat
from app.api import common
from app.api.v2 import devices
from app.main import app
from app.models import ChatMessage, CrewMember, DailyBriefing, Nudge, Project, ProjectTask, TeamChatMessage

TODAY = date(2026, 12, 6)


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(crew_life, "local_today", lambda session: TODAY)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


@pytest.fixture
def calls(monkeypatch):
    """Stand-ins for the crew's model: count every turn, never reach Claude."""
    seen = {"member": 0, "team": 0}

    async def member_turn(session, member, thread, content):
        seen["member"] += 1
        session.add(ChatMessage(thread_id=thread.id, role="user", content=content))
        session.add(ChatMessage(thread_id=thread.id, role="assistant", content=f"On it, from {member.name}.",
                                approval_action=json.dumps({"tool": "update_project", "arguments": {"project_id": 1, "changes": {"deadline": "2026-12-20"}}}),
                                approval_status="pending"))
        session.commit()
        return list(session.exec(select(ChatMessage).where(ChatMessage.thread_id == thread.id)).all())

    async def team_turn(session, content, mode="crew"):
        seen["team"] += 1
        session.add(TeamChatMessage(role="user", speaker="You", content=content))
        session.add(TeamChatMessage(role="assistant", speaker="Eleanor", content="Filed under Bravado Score."))
        session.commit()
        return list(session.exec(select(TeamChatMessage)).all())

    async def quiet(*args, **kwargs):
        return None

    monkeypatch.setattr(crew_chat, "send_message", member_turn)
    monkeypatch.setattr(team_chat, "send_message", team_turn)
    monkeypatch.setattr(notifications, "deliver_chat_reply", quiet)
    return seen


@pytest.fixture
def ship(db):
    db.add(Project(id=1, title="Bravado Score", status="active", deadline=date(2026, 12, 8)))
    db.add(ProjectTask(id=5, project_id=1, title="Score V1"))
    db.add(CrewMember(id=1, name="Eleanor", role="Execution", seat="project_lead", home_room="studio", color="#E8843A"))
    db.commit()
    return db


@pytest.fixture
def client(db, monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, common.session_dep, lambda: db)
    monkeypatch.setenv("APP_PASSWORD", "open-sesame")
    devices._pair_failures.clear()
    client = TestClient(app)
    token = client.post("/api/v2/devices/pair", json={"password": "open-sesame", "name": "Test"}).json()["token"]
    client.headers["Authorization"] = f"Bearer {token}"
    return client


@pytest.mark.parametrize("action,title,line", [
    ({"tool": "update_project", "arguments": {"project_id": 1, "changes": {"deadline": "2026-12-20", "deadline_status": "has_deadline"}}}, "Change Bravado Score", "Date → Sun 20 Dec"),
    ({"tool": "create_project_task", "arguments": {"project_id": 1, "title": "Cue sheet", "due_date": "2026-12-09"}},
     "Add a mission to Bravado Score: Cue sheet", "Due Wed 9 Dec"),
    ({"tool": "create_project", "arguments": {"title": "Tiny game", "description": "A weekend jam."}}, "Start a new project: Tiny game", "A weekend jam."),
])
def test_proposals_read_as_plain_sentences(ship, action, title, line):
    result = crew_view.proposal(ship, json.dumps(action))
    assert result["title"] == title and line in result["lines"]
    assert not any("has_deadline" in text or "Deadline status" in text for text in result["lines"])


def test_member_chat_round_trip_with_approval(client, ship, calls):
    crew = client.get("/api/v2/crew").json()
    assert [row["key"] for row in crew] == ["main", "1"]
    page = client.post("/api/v2/chat/1", json={"content": "Push the Bravado date back?", "client_id": "m-1"}).json()
    assert calls["member"] == 1
    reply = page["messages"][-1]
    assert reply["speaker"] == "Eleanor" and reply["approval"]["pending"] and reply["approval"]["title"] == "Change Bravado Score"
    approved = client.post(f"/api/v2/chat/1/approvals/{reply['id']}", json={"approved": True}).json()
    assert approved["messages"][-1]["approval"]["status"] == "approved"
    assert ship.get(Project, 1).deadline == date(2026, 12, 20)


def test_a_resent_message_is_answered_once(client, ship, calls):
    client.post("/api/v2/chat/1", json={"content": "Hello", "client_id": "same"})
    client.post("/api/v2/chat/1", json={"content": "Hello", "client_id": "same"})
    client.post("/api/v2/chat/main", json={"content": "Dump: idea for a cue", "client_id": "team-1"})
    client.post("/api/v2/chat/main", json={"content": "Dump: idea for a cue", "client_id": "team-1"})
    assert calls == {"member": 1, "team": 1}


def test_unknown_crew_member_is_404(client, ship, calls):
    assert client.get("/api/v2/chat/99").status_code == 404
    assert client.get("/api/v2/chat/eleanor").status_code == 404


def test_room_notes_come_from_the_briefing_and_recent_nudges(ship):
    ship.add(DailyBriefing(date_key=TODAY.isoformat(), timezone="Australia/Melbourne",
                           content=json.dumps({"crew_notes": [{"speaker": "Eleanor", "message": "Score V1 first."}]})))
    ship.commit()
    assert crew_view.room_notes(ship, TODAY)[1]["text"] == "Score V1 first."
    ship.add(Nudge(title="Bravado is due Tuesday", message="...", kind="follow_up", crew_member_id=1))
    ship.add(Nudge(title="Old news", message="...", kind="follow_up", crew_member_id=1,
                   created_at=datetime.now(timezone.utc) - timedelta(days=3)))
    ship.commit()
    assert crew_view.room_notes(ship, TODAY)[1]["text"] == "Bravado is due Tuesday"


def test_migration_0020_adds_client_ids_and_keeps_messages(tmp_path):
    import importlib.util
    from pathlib import Path

    from alembic.operations import Operations
    from alembic.runtime.migration import MigrationContext

    path = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0020_chat_client_ids.py"
    spec = importlib.util.spec_from_file_location("m0020", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with engine.begin() as connection:
        connection.exec_driver_sql("CREATE TABLE chatmessage (id INTEGER PRIMARY KEY, content VARCHAR NOT NULL)")
        connection.exec_driver_sql("CREATE TABLE teamchatmessage (id INTEGER PRIMARY KEY, content VARCHAR NOT NULL)")
        connection.exec_driver_sql("INSERT INTO chatmessage (content) VALUES ('keep me')")
    for _ in range(2):
        with engine.begin() as connection:
            with Operations.context(MigrationContext.configure(connection)):
                module.upgrade()
    with engine.connect() as connection:
        assert connection.exec_driver_sql("SELECT content, client_id FROM chatmessage").one() == ("keep me", "")


def test_a_resend_while_the_first_is_still_being_answered_waits(client, ship, calls):
    from app.api.v2 import crew as crew_routes
    crew_routes._in_flight.add("slow-1")
    try:
        client.post("/api/v2/chat/1", json={"content": "Hello again", "client_id": "slow-1"})
    finally:
        crew_routes._in_flight.discard("slow-1")
    assert calls["member"] == 0
