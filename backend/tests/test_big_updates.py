"""Big Main Chat updates become a card of separate approvals, and a reply corrects what's still waiting."""
import json
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine, select

from app import big_updates, calendar_service, crew_life
from app.api import common
from app.main import app
from app.models import CalendarEvent, CalendarSyncStatus, CrewMember, Project, ProjectTask, TeamChatMessage

TODAY = date(2026, 11, 24)  # a Tuesday
ZONE = ZoneInfo("Australia/Melbourne")
MESSAGE = ("Georgy Girl is finished, add a gala on the 5th, Bravado deadline is now the 8th and it's in progress, "
           "and JetLance meetings are on Tuesdays now")


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(crew_life, "local_today", lambda session: TODAY)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(CalendarSyncStatus(synced_at=datetime.now(timezone.utc)))
        session.add(CrewMember(name="Eleanor", role="Producer"))
        session.commit()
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


def answers(monkeypatch, *replies):
    """Stand in for the model: each call returns the next prepared extraction."""
    queue = list(replies)

    async def fake(session, member, messages):
        found = queue.pop(0)
        return None if found is None else {**found, "_provider": "test", "_model": "test"}
    monkeypatch.setattr(big_updates, "_extract", fake)


def items(message: TeamChatMessage) -> list[dict]:
    return json.loads(message.approval_action)["arguments"]["items"]


def test_spotting_a_big_update():
    assert big_updates.looks_like_big_update(MESSAGE)
    assert not big_updates.looks_like_big_update("Can you finish Georgy Girl and add a gala on the 5th?")
    assert not big_updates.looks_like_big_update("How is Bravado going?")
    assert not big_updates.looks_like_big_update("Make Bravado high priority")


def test_the_example_update_end_to_end(client, db, monkeypatch):
    georgy = add(db, Project(title="Georgy Girl", status="active"))
    bravado = add(db, Project(title="Bravado Score", status="idea"))
    jetlance = add(db, Project(title="JetLance", status="active"))
    # The meeting and the dentist are always ahead of today (the code only borrows times from upcoming events).
    today = datetime.now(ZONE).date()
    next_monday = today + timedelta(days=(0 - today.weekday()) % 7 or 7)
    monday = datetime.combine(next_monday, datetime.min.time(), ZONE).replace(hour=10)  # Monday 10am
    add(db, CalendarEvent(external_key="m1", uid="m1", calendar_name="Work", title="JetLance meeting",
                          start_at=monday.astimezone(timezone.utc), end_at=(monday + timedelta(hours=1)).astimezone(timezone.utc)))
    tuesday = monday + timedelta(days=1, minutes=30)
    add(db, CalendarEvent(external_key="d1", uid="d1", calendar_name="Home", title="Dentist",
                          start_at=tuesday.astimezone(timezone.utc), end_at=(tuesday + timedelta(hours=1)).astimezone(timezone.utc)))
    answers(monkeypatch, {"about_these_changes": True, "reply": "Big week. Here's what I've got.", "changes": [
        {"type": "quest_status", "quest_id": georgy.id, "status": "done", "quote": "Georgy Girl is finished"},
        {"type": "add_event", "title": "Gala", "date": "2026-12-05", "quote": "add a gala on the 5th"},
        {"type": "quest_deadline", "quest_id": bravado.id, "date": "2026-12-08", "quote": "Bravado deadline is now the 8th"},
        {"type": "quest_status", "quest_id": bravado.id, "status": "active", "quote": "it's in progress"},
        {"type": "weekly_event", "title": "JetLance meeting", "weekday": "Tuesday", "quest_id": jetlance.id, "quote": "JetLance meetings are on Tuesdays now"},
    ]})
    written = []
    monkeypatch.setattr(calendar_service, "create_event", lambda title, start, end, description, weekly=False: written.append((title, start, weekly)) or f"uid-{len(written)}")

    client.post("/api/team-chat", json={"content": MESSAGE, "mode": "roundtable"})
    card = db.exec(select(TeamChatMessage).where(TeamChatMessage.kind == "update_batch")).one()
    found = items(card)
    assert [item["summary"] for item in found] == [
        "Finish: Georgy Girl", "Add Gala on Sat 05 Dec", "Bravado Score deadline → Tue 08 Dec",
        "Mark in progress: Bravado Score", "JetLance meeting every Tuesday, 10:00 am"]
    weekly = found[4]
    assert weekly["action"]["arguments"]["start_time"] == "10:00"  # borrowed from the Monday meeting
    assert "move or delete that one yourself" in weekly["warning"] and f"Dentist on {tuesday:%a %d %b}" in weekly["warning"]

    # Approve one on its own, then the rest together.
    client.post(f"/api/team-chat/approvals/{card.id}", json={"approved": True, "selected": ["1"]})
    db.refresh(georgy)
    assert georgy.status == "done" and not georgy.quest_active
    db.refresh(card)
    assert card.approval_status == "pending" and items(card)[0]["status"] == "approved" and items(card)[1]["status"] == "pending"
    client.post(f"/api/team-chat/approvals/{card.id}", json={"approved": True})
    db.refresh(card)
    db.refresh(bravado)
    assert card.approval_status == "done" and {item["status"] for item in items(card)} == {"approved"}
    assert bravado.deadline == date(2026, 12, 8) and bravado.status == "active" and bravado.quest_active
    assert [(title, weekly) for title, _, weekly in written] == [("Gala", False), ("JetLance meeting", True)]
    assert written[0][1] == date(2026, 12, 5)  # all day
    assert "Remember to move or delete" in items(card)[4]["note"]


def test_a_reply_corrects_only_whats_left(client, db, monkeypatch):
    georgy = add(db, Project(title="Georgy Girl", status="active"))
    bravado = add(db, Project(title="Bravado Score", status="active"))
    answers(monkeypatch,
            {"about_these_changes": True, "reply": "Here you go.", "changes": [
                {"type": "quest_status", "quest_id": georgy.id, "status": "done", "quote": "Georgy Girl is finished"},
                {"type": "quest_deadline", "quest_id": bravado.id, "date": "2026-12-18", "quote": "Bravado deadline the 18th"},
                {"type": "quest_status", "quest_id": bravado.id, "status": "paused", "quote": "it's on hold"}]},
            {"about_these_changes": True, "reply": "Fixed the date.", "changes": [
                {"type": "quest_deadline", "quest_id": bravado.id, "date": "2026-12-08", "quote": "the 8th, not the 18th"}]})
    client.post("/api/team-chat", json={"content": "Georgy Girl is finished, and the Bravado deadline is now the 8th", "mode": "roundtable"})
    first = db.exec(select(TeamChatMessage).where(TeamChatMessage.kind == "update_batch")).one()
    client.post(f"/api/team-chat/approvals/{first.id}", json={"approved": True, "selected": ["1"]})

    client.post("/api/team-chat", json={"content": "The deadline is the 8th, not the 18th", "mode": "roundtable"})
    cards = db.exec(select(TeamChatMessage).where(TeamChatMessage.kind == "update_batch").order_by(TeamChatMessage.id)).all()
    assert len(cards) == 2
    assert [item["status"] for item in items(cards[0])] == ["approved", "replaced", "replaced"] and cards[0].approval_status == "done"
    # The untouched item carries over as it was; only the corrected one is redone.
    assert [item["summary"] for item in items(cards[1])] == ["Bravado Score deadline → Tue 08 Dec", "Pause: Bravado Score"]
    assert json.loads(cards[1].approval_action)["arguments"]["approved_before"] == ["Finish: Georgy Girl"]

    client.post("/api/team-chat", json={"content": "approve all", "mode": "roundtable"})
    db.refresh(bravado)
    assert bravado.deadline == date(2026, 12, 8)


def test_missing_details_ask_instead_of_guessing(client, db, monkeypatch):
    answers(monkeypatch, {"about_these_changes": True, "reply": "One question.", "changes": [
        {"type": "weekly_event", "title": "Choir", "weekday": "Thursday", "quote": "choir is on Thursdays"},
        {"type": "quest_status", "quest_id": 999, "status": "done", "quote": "the old thing is done"}]})
    client.post("/api/team-chat", json={"content": "Choir is on Thursdays now, and the old thing is done", "mode": "roundtable"})
    card = db.exec(select(TeamChatMessage).where(TeamChatMessage.kind == "update_batch")).one()
    assert [item["status"] for item in items(card)] == ["needs_info", "needs_info"]
    assert "What time" in items(card)[0]["warning"]
    client.post(f"/api/team-chat/approvals/{card.id}", json={"approved": False, "selected": ["2"]})
    db.refresh(card)
    assert [item["status"] for item in items(card)] == ["needs_info", "dismissed"] and card.approval_status == "pending"


def test_what_marcus_said_beats_a_sloppy_model(client, db, monkeypatch):
    """A small local model may leave out ids, weekdays and statuses, or pick a past date; his words fill the gaps."""
    bravado = add(db, Project(title="Bravado Score", status="idea"))
    add(db, Project(title="Georgy Girl: The Seekers Musical", status="active"))
    answers(monkeypatch, {"about_these_changes": True, "reply": "", "changes": [
        {"type": "quest_status", "quest_id": 0, "quote": "Georgy Girl is finished."},
        {"type": "add_event", "title": "Gala event on Thu 05 Nov", "date": "2026-11-05", "quote": "Add the gala on the 5th."},
        {"type": "quest_deadline", "quest": "Bravado", "quote": "Bravado deadline is now the 8th"},
        {"type": "weekly_event", "quote": "JetLance meetings are on Tuesdays now.", "start_time": "17:00"}]})
    client.post("/api/team-chat", json={"content": MESSAGE, "mode": "roundtable"})
    card = db.exec(select(TeamChatMessage).where(TeamChatMessage.kind == "update_batch")).one()
    assert [item["summary"] for item in items(card)] == [
        "Finish: Georgy Girl: The Seekers Musical", "Add Gala on Sat 05 Dec", "Bravado Score deadline → Tue 08 Dec",
        "JetLance meeting every Tuesday, 5:00 pm"]
    assert bravado.id


def test_a_reply_can_cancel_one_and_fill_in_a_time(client, db, monkeypatch):
    answers(monkeypatch,
            {"about_these_changes": True, "reply": "", "changes": [
                {"type": "add_event", "title": "Gala", "date": "2026-12-05", "quote": "the gala on the 5th"},
                {"type": "add_event", "title": "Drinks", "date": "2026-12-03", "quote": "drinks on the 3rd"}]},
            {"about_these_changes": True, "reply": "", "remove": ["2"], "changes": [
                {"type": "add_event", "title": "Gala", "date": "2026-12-06", "quote": "the gala is on the 6th at 7pm"}]})
    client.post("/api/team-chat", json={"content": "Add the gala on the 5th, and drinks on the 3rd", "mode": "roundtable"})
    client.post("/api/team-chat", json={"content": "Scrap the drinks. The gala is on the 6th at 7pm", "mode": "roundtable"})
    latest = db.exec(select(TeamChatMessage).where(TeamChatMessage.kind == "update_batch").order_by(TeamChatMessage.id.desc())).first()
    assert [item["summary"] for item in items(latest)] == ["Add Gala on Sun 06 Dec"]
    assert items(latest)[0]["action"]["arguments"]["start_time"] == "19:00"
