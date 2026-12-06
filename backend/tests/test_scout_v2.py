"""Phase 2 slice D: the Scout. Ranking, the weekly picks and the deadline nudge are plain rules; moves need approval."""
import json
from datetime import date, datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine, select

from app import approvals, calendar_service, crew_actions, crew_life, rooms, scout
from app.api import common
from app.api.v2 import devices
from app.main import app
from app.models import CrewMember, NotificationSettings, Opportunity, Room, ScheduleSettings

WEDNESDAY = date(2026, 12, 9)
SUNDAY = date(2026, 12, 13)


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(crew_life, "local_today", lambda session: WEDNESDAY)
    monkeypatch.setattr(calendar_service, "working_hours", lambda: {"timezone": "Australia/Melbourne", "start": "09:00", "end": "21:00"})
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(NotificationSettings(timezone="Australia/Melbourne"))
        session.add(ScheduleSettings())
        session.add(CrewMember(name="Eleanor", backend="ollama", model_name="qwen3"))
        session.commit()
        rooms.seed(session)
        yield session


@pytest.fixture
def client(db, monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, common.session_dep, lambda: db)
    monkeypatch.setenv("APP_PASSWORD", "open-sesame")
    devices._pair_failures.clear()
    client = TestClient(app)
    token = client.post("/api/v2/devices/pair", json={"password": "open-sesame", "name": "Test"}).json()["token"]
    client.headers["Authorization"] = f"Bearer {token}"
    return client


def _opp(db, title, financial=0, fit=None, effort=None, stage="new", deadline=None, seen=datetime(2026, 12, 7, tzinfo=timezone.utc)):
    item = Opportunity(title=title, pipeline_stage=stage, score_dimensions=json.dumps({"financial": financial}),
                       opportunity_fit_score=fit, estimated_effort_hours=effort, deadline=deadline, first_seen_at=seen)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def test_anchor_income_first_then_fit_then_effort(db):
    big = _opp(db, "Big fit", financial=2, fit=95, effort=2)
    anchor = _opp(db, "Steady contract", financial=4, fit=60, effort=40)
    quick = _opp(db, "Quick one", financial=1, fit=80, effort=2)
    slow = _opp(db, "Slow one", financial=1, fit=80, effort=30)
    unknown = _opp(db, "Not scored", financial=0)
    assert [item.title for item in scout.ranked([unknown, slow, quick, big, anchor])] == [
        "Steady contract", "Big fit", "Quick one", "Slow one", "Not scored"]
    assert scout.reason(anchor) == "Anchor income · fit 60 · about 5 days"
    assert scout.reason(unknown) == "Not scored yet"
    old = Opportunity(title="Old score", fit_score=4)
    assert scout.fit(old) == 80


def test_choosing_the_scout_seats_them_once(client, db):
    assert client.get("/api/v2/scout").json()["scout"] is None
    made = client.post("/api/v2/scout", json={"name": "Juno"}).json()
    member = db.get(CrewMember, made["id"])
    assert (member.seat, member.home_room, member.role, member.model_name) == ("scout", "shuttle", "Opportunities Officer", "qwen3")
    assert db.get(Room, "shuttle").crew_member_id == member.id
    again = client.post("/api/v2/scout", json={"name": "Juno Vega"}).json()
    assert again["id"] == member.id and again["name"] == "Juno Vega"
    assert len(db.exec(select(CrewMember).where(CrewMember.seat == "scout")).all()) == 1
    assert client.post("/api/v2/scout", json={"name": "   "}).status_code == 422
    assert client.get("/api/v2/scout").json()["scout"]["name"] == "Juno Vega"


def test_one_brought_aboard_as_scout_takes_the_job_title(client, db):
    made = client.post("/api/v2/scout", json={"name": "Juno"}).json()
    member = db.get(CrewMember, made["id"])
    member.role = "Scout"
    db.add(member)
    db.commit()
    assert client.get("/api/v2/scout").json()["scout"]["role"] == "Opportunities Officer"
    member.role = "Gig hunter"  # one Marcus wrote himself stays
    db.add(member)
    db.commit()
    assert client.get("/api/v2/scout").json()["scout"]["role"] == "Gig hunter"


def test_choosing_someone_else_frees_the_seat_and_keeps_the_old_one(client, db):
    juno = client.post("/api/v2/scout", json={"name": "Juno"}).json()["id"]
    assert client.delete("/api/v2/scout").json()["scout"] is None
    assert client.delete("/api/v2/scout").status_code == 200  # a resend is harmless
    assert db.get(CrewMember, juno).active is False and db.get(Room, "shuttle").crew_member_id is None
    rex = client.post("/api/v2/scout", json={"name": "Rex"}).json()
    assert rex["id"] != juno and rex["role"] == "Opportunities Officer"
    assert db.get(Room, "shuttle").crew_member_id == rex["id"]
    assert client.get("/api/v2/scout").json()["scout"]["name"] == "Rex"


def test_the_weekly_picks(client, db):
    for index in range(7):
        _opp(db, f"Thing {index}", fit=50 + index)
    old = _opp(db, "Seen last month", financial=5, fit=70, stage="interested", seen=datetime(2026, 11, 1, tzinfo=timezone.utc),
               deadline=date(2026, 12, 11))
    _opp(db, "Already sent", financial=5, fit=99, stage="applied")
    body = client.get("/api/v2/scout").json()
    assert body["week_of"] == "2026-12-06" and body["open"] == 8 and body["new_this_week"] == 7
    assert [pick["title"] for pick in body["picks"]] == ["Seen last month", "Thing 6", "Thing 5", "Thing 4", "Thing 3"]
    first = body["picks"][0]
    assert first["anchor"] and not first["new_this_week"] and first["closes_this_week"] and first["phone_stage"] == "shortlisted"
    assert body["closing"] == [old.id]


def test_only_a_deadline_before_sunday_comes_early(db):
    soon = _opp(db, "Closes Friday", fit=60, deadline=date(2026, 12, 11))
    _opp(db, "Closes next week", fit=90, deadline=date(2026, 12, 14))
    _opp(db, "Already sent", deadline=date(2026, 12, 10), stage="applied")
    found = scout.bridge_candidates(db, WEDNESDAY)
    assert [row["title"] for row in found] == ["Closes in 2 days: Closes Friday"]
    assert found[0]["opportunity_id"] == soon.id and found[0]["room"] == "shuttle"
    # Sunday brings the picks instead, and only once there's a Scout to bring them.
    assert scout.bridge_candidates(db, SUNDAY) == []
    scout.hire(db, "Juno")
    sunday = scout.bridge_candidates(db, SUNDAY)
    assert [row["title"] for row in sunday] == ["Juno's picks are in"]
    assert "best: Closes next week" in sunday[0]["detail"]


def test_shortlist_and_park_need_approval(db):
    found = _opp(db, "Found one", fit=70)
    meh = _opp(db, "Meh", fit=30, stage="interested")
    shortlist = crew_actions._build_move_opportunity(db, {"opportunity_id": found.id, "to": "shortlisted", "reason": "Strong fit"})
    assert shortlist["summary"] == "Shortlist: Found one — Strong fit"
    assert db.get(Opportunity, found.id).pipeline_stage == "new"  # nothing moves until Marcus approves
    approvals.apply_action(db, shortlist["action"])
    assert db.get(Opportunity, found.id).pipeline_stage == "interested"
    park = crew_actions._build_move_opportunity(db, {"opportunity_id": meh.id, "to": "parked", "reason": "Too far", "revisit_on": "2027-03-01"})
    approvals.apply_action(db, park["action"])
    parked = db.get(Opportunity, meh.id)
    assert (parked.pipeline_stage, parked.closed_reason, parked.revisit_on) == ("closed", "not_available", date(2027, 3, 1))
    assert "error" in crew_actions._build_move_opportunity(db, {"opportunity_id": 999, "to": "parked", "reason": "x"})
    assert "error" in crew_actions._build_move_opportunity(db, {"opportunity_id": found.id, "to": "parked", "reason": ""})
    assert "error" in crew_actions._build_move_opportunity(db, {"opportunity_id": found.id, "to": "shortlisted", "reason": "again"})
    assert "move_opportunity" in crew_actions.WRITE_TOOLS


def test_the_scout_sees_its_ranking_in_chat(db):
    _opp(db, "Steady contract", financial=4, fit=60)
    member = scout.hire(db, "Juno")
    from app import crew_chat
    prompt = crew_chat._system_prompt(member, [], [], db, "hello")
    assert "1. Steady contract" in prompt and "Anchor income" in prompt


def test_the_card_says_what_moves(db):
    meh = _opp(db, "Meh", fit=30, stage="interested")
    from app import crew_view
    card = crew_view.proposal(db, json.dumps({"tool": "move_opportunity", "arguments": {
        "opportunity_id": meh.id, "to": "parked", "reason": "Too far", "revisit_on": "2027-03-01"}}))
    assert card["title"] == "Park Meh" and card["lines"] == ["Too far", "Look again Mon 1 Mar"]
