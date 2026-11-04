import asyncio
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine, select

from app import approvals, daily_briefings, planning, proactive
from app.api import common, progress
from app.models import (CalendarEvent, ChatMessage, ChatThread, Commitment, Contact, CrewMember, FinancialProfile, Goal,
                        Invoice, Nudge, Opportunity, Project, ProjectTask, ReceivedIncome, TeamChatMessage)

ZONE = ZoneInfo("Australia/Melbourne")


def make_session():
    # StaticPool: API calls run in worker threads and must share the in-memory database.
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    return Session(engine)


def test_week_plan_fits_tasks_into_free_working_time(monkeypatch):
    monkeypatch.setenv("APP_TIMEZONE", "Australia/Melbourne")
    monkeypatch.setenv("WORKDAY_START", "09:00")
    monkeypatch.setenv("WORKDAY_END", "17:00")
    monkeypatch.setenv("WORKDAYS", "1,2,3,4,5")
    monkeypatch.setenv("PLAN_DAILY_FOCUS_MINUTES", "120")
    session = make_session()
    project = Project(title="Album", status="active", priority="high")
    session.add(project)
    session.commit()
    for title in ("Mix track 1", "Mix track 2", "Master"):
        session.add(ProjectTask(project_id=project.id, title=title, estimate_minutes=60, due_date=date(2026, 11, 6)))
    monday = datetime(2026, 11, 2, 8, 0, tzinfo=ZONE)
    session.add(CalendarEvent(external_key="busy", uid="b", title="Client call",
                              start_at=datetime(2026, 11, 2, 9, 0, tzinfo=ZONE).astimezone(timezone.utc),
                              end_at=datetime(2026, 11, 2, 10, 0, tzinfo=ZONE).astimezone(timezone.utc)))
    session.commit()

    plan = planning.plan_week(session, now=monday.astimezone(timezone.utc))

    starts = [datetime.fromisoformat(block["start_at"]).replace(tzinfo=timezone.utc).astimezone(ZONE) for block in plan["blocks"]]
    assert len(starts) == 3
    assert all(start.hour >= 10 or start.date() != monday.date() for start in starts)  # after the call + buffer
    assert sum(1 for start in starts if start.date() == monday.date()) == 2  # 120-minute daily cap
    assert all(9 <= start.hour < 17 and start.isoweekday() <= 5 for start in starts)


def test_income_goal_tracks_three_month_average():
    session = make_session()
    project = Project(title="Commissions")
    session.add(project)
    session.commit()
    today = date(2026, 11, 15)
    for month, amount in ((8, 3000_00), (9, 6000_00), (10, 3000_00)):
        session.add(ReceivedIncome(project_id=project.id, amount_cents=amount, received_on=date(2026, month, 10)))
    goal = Goal(title="Replace my day job", area="financial", tracks="monthly_income", target_value=8000)
    session.add(goal)
    session.commit()
    result = progress.goal_json(session, goal, [project], today)
    assert result["current_value"] == 4000
    assert result["progress_percent"] == 50


def test_paying_an_invoice_logs_received_income():
    session = make_session()
    project = Project(title="Score")
    session.add(project)
    session.commit()
    invoice = Invoice(project_id=project.id, title="Score deposit", amount_cents=1500_00, due_on=date(2026, 11, 1))
    session.add(invoice)
    session.commit()
    paid = progress.mark_invoice_paid(invoice.id, progress.InvoicePaidRequest(received_on=date(2026, 11, 3)), session)
    income = session.exec(select(ReceivedIncome)).one()
    assert paid["status"] == "paid" and income.amount_cents == 1500_00 and paid["paid_income_id"] == income.id


def test_commitment_and_handoff_proposals_apply_on_approval():
    session = make_session()
    eleanor, clara = CrewMember(name="Eleanor", role="Execution"), CrewMember(name="Clara", role="Publicity")
    session.add(eleanor)
    session.add(clara)
    session.commit()
    proposal = approvals.build_proposal(session, "set_commitment", {"title": "Finish the trailer cut", "crew_member_id": eleanor.id})
    assert proposal["summary"].startswith("Commit to today")
    approvals.apply_action(session, proposal["action"])
    assert session.exec(select(Commitment)).one().crew_member_id == eleanor.id

    handoff = approvals.build_proposal(session, "bring_in_crew", {"member_names": ["clara"], "summary": "Trailer is nearly done; plan the release.",
                                                                  "from_member_id": eleanor.id, "from_member": "Eleanor"})
    assert "Clara" in handoff["summary"]
    approvals.apply_action(session, handoff["action"])
    message = session.exec(select(TeamChatMessage)).one()
    assert (message.speaker, message.kind) == ("Eleanor", "handoff")


def test_follow_ups_land_in_the_owners_chat():
    session = make_session()
    maya = CrewMember(name="Maya", role="Career")
    session.add(maya)
    project = Project(title="Score")
    session.add(project)
    session.commit()
    session.add(Invoice(project_id=project.id, title="Final payment", amount_cents=900_00, due_on=date(2026, 10, 20)))
    session.add(Opportunity(title="Arts grant", pipeline_stage="applied", recommended_by="Maya",
                            updated_at=datetime.now(timezone.utc) - timedelta(days=20)))
    session.add(Contact(name="Sam", last_contacted=datetime.now(timezone.utc) - timedelta(days=90)))
    session.commit()
    created = proactive.follow_ups(session, date(2026, 11, 2), budget=5)
    assert {nudge.kind for nudge in created} == {"follow_up"}
    assert len(created) == 3
    thread = session.exec(select(ChatThread).where(ChatThread.member_id == maya.id)).one()
    assert len(session.exec(select(ChatMessage).where(ChatMessage.thread_id == thread.id, ChatMessage.kind == "follow_up")).all()) >= 2
    assert proactive.follow_ups(session, date(2026, 11, 2), budget=5) == []  # deduplicated


def _client(session):
    from app.main import app
    app.dependency_overrides[common.session_dep] = lambda: session
    return app


def test_today_and_conversations_endpoints(monkeypatch):
    session = make_session()
    member = CrewMember(name="Eleanor", role="Execution")
    session.add(member)
    session.add(FinancialProfile(replacement_income_target=5000))
    session.commit()
    thread = ChatThread(member_id=member.id)
    session.add(thread)
    session.commit()
    for index in range(45):
        session.add(ChatMessage(thread_id=thread.id, role="assistant" if index % 2 else "user", content=f"message {index}"))
    session.commit()
    monkeypatch.setenv("APP_PASSWORD", "")

    async def no_background_notes(*args, **kwargs):
        return None

    # The real background pass opens the app's own database; keep tests isolated.
    monkeypatch.setattr(daily_briefings, "complete_pending_notes", no_background_notes)
    app = _client(session)

    async def call():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://starship") as client:
            tabs = (await client.get("/api/conversations")).json()
            page = (await client.get(f"/api/chat/members/{member.id}")).json()
            older = (await client.get(f"/api/chat/members/{member.id}", params={"before_id": page["messages"][0]["id"]})).json()
            found = (await client.get("/api/chat/search", params={"q": "message 3"})).json()
            today = (await client.get("/api/today")).json()
            return tabs, page, older, found, today

    try:
        tabs, page, older, found, today = asyncio.run(call())
    finally:
        app.dependency_overrides.clear()
    assert tabs[0]["key"] == "main" and tabs[1]["unread"] == 22
    assert len(page["messages"]) == 40 and page["has_more"]
    assert len(older["messages"]) == 5 and not older["has_more"]
    assert any(hit["content"] == "message 3" for hit in found)
    assert {"steps", "briefing", "commitments", "goals", "projects", "crew_activity", "money", "counts"} <= set(today)
    assert today["counts"]["chat_unread"] == 0  # opening the thread marked it read


def test_crew_get_stable_identity_colours():
    from app import tools
    session = make_session()
    for name in ("Maya", "Eleanor", "Clara", "Jonah"):
        session.add(CrewMember(name=name))
    session.commit()
    tools.ensure_crew_colors(session)
    colours = {member.name: member.color for member in session.exec(select(CrewMember)).all()}
    assert colours["Eleanor"] == "#FF8A24" and colours["Clara"] == "#F4C92E" and colours["Maya"] == "#8FB3B2"
    assert colours["Jonah"] not in {"#FF8A24", "#F4C92E", "#8FB3B2"}
    added = tools.create_crew_member(session, CrewMember(name="Rae"))
    assert added.color not in set(colours.values())
