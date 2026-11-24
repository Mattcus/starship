"""Morning, evening and surprise rounds: each member decides alone; several voices become a huddle."""
import asyncio
import json
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine, select

from app import ai, crew_rhythm
from app.api import common
from app.main import app
from app.models import CalendarEvent, ChatMessage, CheckInFeedback, CrewMember, Nudge, ProactiveReview, TeamChatMessage

ZONE = ZoneInfo("Australia/Melbourne")


def at(hour: int, minute: int = 0, day: int = 24) -> datetime:
    return datetime(2026, 11, day, hour, minute, tzinfo=ZONE)


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        for name, role in (("Eleanor", "Production and execution director"), ("Clara", "Publicist and marketing manager"), ("Maya", "Wellbeing and career advisor")):
            session.add(CrewMember(name=name, role=role))
        session.commit()
        yield session


def crew_says(monkeypatch, takes: dict, replies: list | None = None):
    """Each member's answer by name; the huddle-reply pass returns `replies`."""
    seen = []

    async def fake(member, messages, tool_schemas=None, force_tool=None):
        system = messages[0]["content"]
        if system.startswith("These crew members just posted"):
            return ai.Completion(json.dumps({"replies": replies or []}), [], "ollama", "test")
        seen.append((member.name, system))
        text = takes.get(member.name)
        body = {"should_message": True, "message": text, "topic": "a thing"} if text else {"should_message": False}
        return ai.Completion(json.dumps(body), [], "ollama", "test")
    monkeypatch.setattr(ai, "complete", fake)
    return seen


def run(db, name, when):
    return asyncio.run(crew_rhythm.run_round(db, name, when, budget=8))


def test_rounds_happen_once_in_their_windows_and_the_surprise_moves_each_day(db):
    assert crew_rhythm.due_round(db, at(7, 59)) is None
    assert crew_rhythm.due_round(db, at(8, 5)) == "morning"
    db.add(ProactiveReview(source_key="round-2026-11-24-morning", crew_member_id=0, result="quiet"))
    db.commit()
    assert crew_rhythm.due_round(db, at(9)) is None
    surprise = crew_rhythm.surprise_time(date(2026, 11, 24))
    assert time(11, 30) <= surprise <= time(18, 0)
    assert len({crew_rhythm.surprise_time(date(2026, 11, day)) for day in range(1, 15)}) > 5
    after = datetime.combine(date(2026, 11, 24), surprise, ZONE) + timedelta(minutes=1)
    assert crew_rhythm.due_round(db, after) == "surprise"
    assert crew_rhythm.due_round(db, at(19)) == "evening"


def test_the_surprise_waits_while_he_is_busy(db):
    surprise = datetime.combine(date(2026, 11, 24), crew_rhythm.surprise_time(date(2026, 11, 24)), ZONE) + timedelta(minutes=5)
    db.add(ProactiveReview(source_key="round-2026-11-24-morning", crew_member_id=0, result="quiet"))
    db.add(CalendarEvent(external_key="x", uid="x", title="Rehearsal", start_at=(surprise - timedelta(hours=1)).astimezone(timezone.utc),
                         end_at=(surprise + timedelta(hours=1)).astimezone(timezone.utc)))
    db.commit()
    assert crew_rhythm.due_round(db, surprise) is None
    assert crew_rhythm.due_round(db, surprise + timedelta(hours=1, minutes=5)) == "surprise"


def test_a_quiet_round_sends_nothing(db, monkeypatch):
    crew_says(monkeypatch, {})
    assert run(db, "morning", at(8, 5)) == []
    assert db.exec(select(Nudge)).first() is None and db.exec(select(ChatMessage)).first() is None


def test_one_voice_goes_to_their_private_chat(db, monkeypatch):
    crew_says(monkeypatch, {"Clara": "Georgy Girl just wrapped. Worth a thank-you post to the cast while it's fresh?"})
    nudges = run(db, "surprise", at(14))
    assert [nudge.crew_member_id for nudge in nudges] == [2]
    posted = db.exec(select(ChatMessage)).one()
    assert posted.kind == "idea" and posted.content.startswith("Georgy Girl")
    assert db.exec(select(TeamChatMessage)).first() is None


def test_several_voices_become_a_huddle_with_replies(db, monkeypatch):
    seen = crew_says(monkeypatch, {"Eleanor": "Bravado is due Tuesday; today's the day for the cue edits.",
                                   "Maya": "Big week. Keep tonight light if you can."},
                     replies=[{"speaker": "Maya", "text": "Agree with Eleanor, cue edits first and then rest."},
                              {"speaker": "Nobody", "text": "ignored"}])
    nudges = run(db, "morning", at(8, 5))
    huddle = db.exec(select(TeamChatMessage).where(TeamChatMessage.kind == "huddle").order_by(TeamChatMessage.id)).all()
    assert [row.speaker for row in huddle][-1] == "Maya" and len(huddle) == 3
    assert len(nudges) == 1 and nudges[0].kind == "huddle"
    # Whoever spoke later saw what their teammates had already said.
    later = [system for name, system in seen if "Said by teammates in this round:\n- Nobody yet." not in system]
    assert later


def test_less_of_this_steers_the_next_round(db, monkeypatch):
    client_db = db
    monkeypatch.setitem(app.dependency_overrides, common.session_dep, lambda: client_db)
    monkeypatch.setitem(app.dependency_overrides, common.require_auth, lambda: None)
    crew_says(monkeypatch, {"Clara": "Post about the jam on socials?"})
    run(db, "morning", at(8, 5))
    message = db.exec(select(ChatMessage)).one()
    assert TestClient(app).post("/api/check-ins/less", json={"message_id": message.id}).status_code == 200
    assert db.exec(select(CheckInFeedback)).one().member_name == "Clara"
    seen = crew_says(monkeypatch, {})
    run(db, "evening", at(19))
    assert any("Clara: Post about the jam on socials?" in system for _, system in seen)


def test_a_point_already_made_is_dropped_even_if_the_model_misses_it():
    maya = "The Bravado Score deadline is seven days out, so block a two-hour window this week for Score V1."
    clara = "Since the Bravado Score deadline is seven days away, it'd be wise to block a two-hour window for Score V1."
    assert crew_rhythm.repeats(clara, [maya])
    assert not crew_rhythm.repeats("Georgy Girl wrapped. A thank-you post to the cast would land well.", [maya])
