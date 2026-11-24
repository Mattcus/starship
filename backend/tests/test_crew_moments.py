"""Crew check-ins happen one at a time, only with a real reason, and can carry a suggested mission."""
import asyncio
import json
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine, select

from app import ai, approvals, crew_moments
from app.models import ChatMessage, CrewMember, Opportunity, Project, ProjectTask

ZONE = ZoneInfo("Australia/Melbourne")
TODAY = date(2026, 11, 24)


def at(hour: int) -> datetime:
    return datetime(2026, 11, 24, hour, 0, tzinfo=ZONE)


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        for name, role in (("Eleanor", "Production and execution director"), ("Clara", "Publicist and marketing manager"), ("Maya", "Wellbeing and career advisor")):
            session.add(CrewMember(name=name, role=role))
        session.commit()
        yield session


@pytest.fixture(autouse=True)
def quiet_model(monkeypatch):
    async def reply(*args, **kwargs):
        return ai.Completion('{"should_message": true, "message": "Quick one about this."}', [], "ollama", "test")
    monkeypatch.setattr(ai, "complete", reply)


def add(db, row):
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def crew(db):
    return list(db.exec(select(CrewMember)).all())


def test_nothing_to_say_means_no_check_in(db):
    add(db, Project(title="Calm quest", status="active"))
    assert crew_moments.next_check_in(db, crew(db), at(15)) is None


def test_reasons_go_to_the_right_person_in_their_own_time(db):
    quest = add(db, Project(title="Bravado Score", status="active"))
    add(db, ProjectTask(project_id=quest.id, title="Score V1", due_date=TODAY + timedelta(days=1)))
    # Eleanor owns deadlines; her part of the day starts first.
    assert crew_moments.next_check_in(db, crew(db), at(8)) is None
    member, reason = crew_moments.next_check_in(db, crew(db), at(9))
    assert member.name == "Eleanor" and reason.key.startswith("due-")
    asyncio.run(crew_moments.check_in(db, member, reason))
    # Said once; and nobody else speaks within two hours.
    finished = add(db, Project(title="Georgy Girl", status="done", updated_at=datetime.now(timezone.utc)))
    assert crew_moments.next_check_in(db, crew(db), at(9)) is None
    assert finished.id


def test_spacing_and_one_per_member_per_day(db, monkeypatch):
    quest = add(db, Project(title="Bravado Score", status="active"))
    add(db, ProjectTask(project_id=quest.id, title="Score V1", due_date=TODAY))
    add(db, ProjectTask(project_id=quest.id, title="Mix", due_date=TODAY + timedelta(days=1)))
    member, reason = crew_moments.next_check_in(db, crew(db), at(9))
    asyncio.run(crew_moments.check_in(db, member, reason))
    # Pretend that check-in was three hours ago: Eleanor has had her say today, so the second deadline waits.
    monkeypatch.setattr(crew_moments, "SPACING", timedelta(seconds=0))
    assert crew_moments.next_check_in(db, crew(db), at(12)) is None


def test_a_finished_quest_brings_a_suggested_mission(db):
    parent = add(db, Project(title="Earn my living", status="active", quest_type="main"))
    add(db, Project(title="Georgy Girl", status="done", parent_id=parent.id, updated_at=datetime.now(timezone.utc)))
    member, reason = crew_moments.next_check_in(db, crew(db), at(14))
    assert member.name == "Clara" and reason.key.startswith("finished-")
    asyncio.run(crew_moments.check_in(db, member, reason))
    posted = db.exec(select(ChatMessage).where(ChatMessage.kind == "check_in")).one()
    action = json.loads(posted.approval_action)
    assert posted.approval_status == "pending" and action["arguments"]["suggested"]
    approvals.apply_action(db, action)
    assert db.exec(select(ProjectTask).where(ProjectTask.project_id == parent.id)).one().title == "Share that Georgy Girl is finished"


def test_an_interested_opportunity_closing_soon_can_become_a_mission(db):
    item = add(db, Opportunity(title="Screen grant", pipeline_stage="interested", deadline=TODAY + timedelta(days=5), recommended_by="Maya"))
    member, reason = crew_moments.next_check_in(db, crew(db), at(20))
    assert member.name == "Maya"
    asyncio.run(crew_moments.check_in(db, member, reason))
    action = json.loads(db.exec(select(ChatMessage).where(ChatMessage.kind == "check_in")).one().approval_action)
    assert action["tool"] == "activate_opportunity"
    approvals.apply_action(db, action)
    db.refresh(item)
    assert item.task_id is not None


def test_a_member_can_decide_not_to_say_it(db, monkeypatch):
    async def no(*args, **kwargs):
        return ai.Completion('{"should_message": false}', [], "ollama", "test")
    monkeypatch.setattr(ai, "complete", no)
    quest = add(db, Project(title="Bravado Score", status="active"))
    add(db, ProjectTask(project_id=quest.id, title="Score V1", due_date=TODAY))
    member, reason = crew_moments.next_check_in(db, crew(db), at(10))
    assert asyncio.run(crew_moments.check_in(db, member, reason)) is None
    assert db.exec(select(ChatMessage)).first() is None
