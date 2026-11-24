"""Marcus's real daily flows, run start to finish through the API with only the model and iCloud faked."""
import json
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine, select

from app import ai, calendar_service, crew_life
from app.api import common
from app.main import app
from app.models import CalendarEvent, ChatMessage, Commitment, CrewMember, Project, ProjectTask, ProposedBlock, TeamChatMessage

MORNING = ("Good Morning crew, today my priorities are to work on the Bravado Score, starting from scratch after a meeting with the "
           "director and receiving picture lock. Then we'll have a quick at-home overview of Georgy Girl, going over entrances and exits "
           "and lighting up my lines. Then it's off to the theatre for another dress rehearsal in the evening.")


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all([CrewMember(name="Eleanor", role="Execution"), CrewMember(name="Maya", role="Wellbeing, career and money"),
                         Project(title="Bravado Score", status="active", priority="high"),
                         Project(title="Georgy Girl", status="active", priority="high")])
        session.commit()
        yield session


@pytest.fixture
def client(db, monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, common.session_dep, lambda: db)
    monkeypatch.setitem(app.dependency_overrides, common.require_auth, lambda: None)
    monkeypatch.setattr(calendar_service, "create_event", lambda *args: f"uid-{args[0]}")
    return TestClient(app)


def local(session, hour, minute=0):
    zone = ZoneInfo("Australia/Melbourne")
    return datetime.combine(crew_life.local_today(session), time(hour, minute), zone)


def model_calls_plan(monkeypatch, session, seen=None):
    plan = {"reply": "Big day. Bravado first while you're fresh.", "date": crew_life.local_today(session).isoformat(),
            "commitments": [{"title": "Restart the Bravado score from picture lock", "project_id": "Bravado Score"}],
            "blocks": [{"title": "Bravado: new score", "start_at": local(session, 9).isoformat(), "end_at": local(session, 12).isoformat(), "project_id": 1},
                       {"title": "Georgy Girl run-through", "start_at": local(session, 19).isoformat(), "end_at": local(session, 20).isoformat()}],
            "project_notes": [{"project_id": 1, "note": "Starting the score from scratch after picture lock."}],
            "warnings": ["Only an hour between the run-through and leaving."]}

    async def fake(member, messages, tool_schemas=None, force_tool=None):
        if seen is not None:
            seen.append(force_tool)
        return ai.Completion("", [{"id": "1", "name": "plan_day", "arguments": plan}], "ollama", "qwen3.5:9b")

    monkeypatch.setattr(ai, "complete", fake)


def test_morning_update_becomes_one_plan_that_applies_only_what_is_ticked(client, db, monkeypatch):
    start, end = local(db, 19).astimezone(timezone.utc), local(db, 22).astimezone(timezone.utc)
    db.add(CalendarEvent(external_key="dress", uid="dress", calendar_name="Personal", title="Dress rehearsal", start_at=start, end_at=end))
    db.commit()
    forced = []
    model_calls_plan(monkeypatch, db, forced)

    page = client.post("/api/team-chat", json={"content": MORNING, "mode": "crew"}).json()
    card = next(item for item in (page["messages"] if isinstance(page, dict) else page) if item["approval_action"])
    assert forced == ["plan_day"]
    assert card["content"].startswith("Big day") and card["approval_status"] == "pending"
    args = json.loads(card["approval_action"])["arguments"]
    kinds = {item["id"]: item for item in args["items"]}
    assert [item["kind"] for item in args["items"]] == ["commitment", "block", "block", "note"]
    # The run-through collides with the booked rehearsal, so it starts unticked and says why.
    clashing = next(item for item in args["items"] if item["title"] == "Georgy Girl run-through")
    assert clashing["checked"] is False and clashing["warning"] == "Overlaps with Dress rehearsal"
    assert args["fixed"][0]["title"] == "Dress rehearsal" and args["warnings"]
    # Nothing is written until it is approved.
    assert db.exec(select(Commitment)).first() is None and db.exec(select(ProposedBlock)).first() is None

    chosen = [item["id"] for item in args["items"] if item["checked"]]
    resolved = client.post(f"/api/team-chat/approvals/{card['id']}", json={"approved": True, "selected": chosen})
    assert resolved.status_code == 200, resolved.text
    results = {item["id"]: item["result"] for item in json.loads(resolved.json()["approval_action"])["arguments"]["items"]}
    assert set(results.values()) == {"done", "skipped"} and results[clashing["id"]] == "skipped"
    # A to-do for the day is now a mission due that day in its quest.
    mission = db.exec(select(ProjectTask).where(ProjectTask.source == "crew")).one()
    assert mission.project_id == 1 and mission.due_date == crew_life.local_today(db)
    assert [block.title for block in db.exec(select(ProposedBlock)).all()] == ["Bravado: new score"]
    assert db.exec(select(CalendarEvent).where(CalendarEvent.title == "Bravado: new score")).one().calendar_name is not None
    assert "from scratch after picture lock" in db.get(Project, 1).notes
    assert client.post(f"/api/team-chat/approvals/{card['id']}", json={"approved": True}).status_code == 409
    assert len(kinds) == 4


def test_a_calendar_failure_keeps_the_rest_of_the_plan(client, db, monkeypatch):
    model_calls_plan(monkeypatch, db)

    def offline(*args):
        raise RuntimeError("Calendar is offline.")

    monkeypatch.setattr(calendar_service, "create_event", offline)
    page = client.post("/api/team-chat", json={"content": MORNING, "mode": "crew"}).json()
    card = next(item for item in page["messages"] if item["approval_action"])
    resolved = client.post(f"/api/team-chat/approvals/{card['id']}", json={"approved": True}).json()
    items = json.loads(resolved["approval_action"])["arguments"]["items"]
    failed = [item for item in items if item.get("result") == "failed"]
    assert failed and failed[0]["error"] == "Calendar is offline."
    assert db.exec(select(ProjectTask).where(ProjectTask.source == "crew")).one().title.startswith("Restart")


def test_typed_yes_really_creates_the_calendar_event(client, db, monkeypatch):
    start = datetime.now(timezone.utc) + timedelta(days=2)
    call = {"id": "1", "name": "propose_calendar_block", "arguments": {"title": "Cue edits", "start_at": start.isoformat(), "end_at": (start + timedelta(hours=1)).isoformat()}}

    async def fake(member, messages, tool_schemas=None, force_tool=None):
        return ai.Completion("", [call], "ollama", "qwen3.5:9b")

    monkeypatch.setattr(ai, "complete", fake)
    client.post("/api/team-chat", json={"content": "Book me cue edits", "mode": "crew"})
    client.post("/api/team-chat", json={"content": "yes", "mode": "crew"})
    block = db.exec(select(ProposedBlock)).one()
    assert (block.status, block.external_uid) == ("approved", "uid-Cue edits")
    assert db.exec(select(CalendarEvent).where(CalendarEvent.uid == "uid-Cue edits")).first() is not None
    card = db.exec(select(TeamChatMessage).where(TeamChatMessage.approval_action != "")).one()
    assert card.approval_status == "approved"


def test_typed_yes_to_a_plan_in_a_private_chat_applies_it(client, db, monkeypatch):
    model_calls_plan(monkeypatch, db)
    member = db.exec(select(CrewMember).where(CrewMember.name == "Eleanor")).one()
    sent = client.post(f"/api/chat/members/{member.id}", json={"content": MORNING})
    assert sent.status_code == 200, sent.text
    assert db.exec(select(ChatMessage).where(ChatMessage.approval_action != "")).one().approval_status == "pending"
    client.post(f"/api/chat/members/{member.id}", json={"content": "yes"})
    assert db.exec(select(ChatMessage).where(ChatMessage.approval_action != "")).one().approval_status == "approved"
    assert db.exec(select(ProjectTask).where(ProjectTask.source == "crew")).one().due_date is not None


def test_ordinary_messages_are_not_treated_as_plans():
    from app.day_plan import looks_like_day_plan
    assert looks_like_day_plan(MORNING)
    assert looks_like_day_plan("Tomorrow I'll start with the JetLance build first thing, then invoices after lunch and a walk.")
    assert not looks_like_day_plan("What should my priorities be today, and then what comes after the Bravado cue edits this week?")
    assert not looks_like_day_plan("Tech rehearsal is tonight")
    assert not looks_like_day_plan("The director loved yesterday's cut of the opening and wants to talk about the ending next month sometime.")


def test_every_create_and_edit_screen_accepts_dates_as_the_browser_sends_them(client, db):
    """The browser always sends dates as text; this bug family has already bitten twice."""
    day = (date.today() + timedelta(days=5)).isoformat()
    project = client.post("/api/projects", json={"title": "New show", "deadline": day})
    assert project.status_code == 201, project.text
    edited = client.patch(f"/api/projects/{project.json()['id']}", json={**project.json(), "deadline": day, "notes": "x"})
    assert edited.status_code == 200, edited.text
    task = client.post(f"/api/projects/{project.json()['id']}/tasks", json={"title": "Task", "due_date": day})
    assert task.status_code in {200, 201}, task.text
    assert task.json()["title"] == "Task"
    changed = client.patch(f"/api/project-tasks/{task.json()['id']}", json={**task.json(), "status": "done", "due_date": day})
    assert changed.status_code == 200, changed.text
    commitment = client.post("/api/commitments", json={"title": "Thing", "for_date": day})
    assert commitment.status_code == 201, commitment.text
    goal = client.post("/api/goals", json={"title": "Goal", "area": "career", "target_date": day})
    assert goal.status_code in {200, 201}, goal.text
    invoice = client.post("/api/invoices", json={"project_id": project.json()["id"], "title": "Inv", "amount": 100, "due_on": day, "issued_on": day})
    assert invoice.status_code == 201, invoice.text
    paid = client.post(f"/api/invoices/{invoice.json()['id']}/paid", json={"received_on": day})
    assert paid.status_code in {200, 201}, paid.text
    opportunity = client.post("/api/opportunities", json={"title": "Grant", "deadline": day, "event_date": day})
    assert opportunity.status_code == 201, opportunity.text
    moved = client.patch(f"/api/opportunities/{opportunity.json()['id']}", json={**opportunity.json(), "pipeline_stage": "interested"})
    assert moved.status_code == 200, moved.text
    contact = client.post("/api/contacts", json={"name": "Ana", "last_contacted": day})
    assert contact.status_code == 201, contact.text
    meeting = client.post("/api/meetings", json={"title": "Weekly", "scheduled_at": f"{day}T09:00:00Z", "recurrence": "weekly", "attendee_ids": []})
    assert meeting.status_code == 201, meeting.text
    today = client.get("/api/today")
    assert today.status_code == 200, today.text


def _past(hours_ago, length=2):
    start = datetime.now(timezone.utc) - timedelta(hours=hours_ago)
    return start, start + timedelta(hours=length)


def test_weekly_review_sets_time_and_commitments_against_goals(client, db, monkeypatch):
    from app import weekly_review
    from app.models import Goal, Nudge
    goal = Goal(title="Earn from composing", area="career", why="Replace the day job")
    db.add(goal)
    db.commit()
    bravado, georgy = db.get(Project, 1), db.get(Project, 2)
    bravado.goal_id = goal.id
    db.add(bravado)
    for index, title in enumerate(["Georgy Girl rehearsal", "Georgy Girl: tech", "Dentist"]):
        start, end = _past(30 + index * 5, 4)
        db.add(CalendarEvent(external_key=f"k{index}", uid=f"u{index}", title=title, start_at=start, end_at=end))
    today = crew_life.local_today(db)
    db.add_all([Commitment(title="Cue sheet", for_date=today, status="done"), Commitment(title="Call the venue", for_date=today - timedelta(days=1), status="dropped"),
                Commitment(title="Call the venue", for_date=today - timedelta(days=2), status="missed")])
    db.commit()

    async def fake(member, messages, tool_schemas=None, force_tool=None):
        assert "Georgy Girl" in messages[0]["content"]
        return ai.Completion('{"note": "Georgy Girl took the week; composing got nothing.", "decision": "Protect Bravado next week?"}', [], "ollama", "qwen3.5:9b")

    monkeypatch.setattr(ai, "complete", fake)
    review = client.post("/api/weekly-reviews/generate").json()["content"]
    hours = {row["title"]: row["hours"] for row in review["projects"]}
    assert hours["Georgy Girl"] == 8 and hours["Bravado Score"] == 0 and review["other_hours"] == 4
    assert review["goals"][0] == {"title": "Earn from composing", "why": "Replace the day job", "hours": 0, "projects": ["Bravado Score"]}
    assert review["commitments"]["kept"] == 1 and review["commitments"]["let_go"] == 2
    assert review["repeated"] == ["Call the venue"] and "Bravado Score" in review["neglected"]
    assert review["note"].startswith("Georgy Girl") and review["decision"] == "Protect Bravado next week?"
    # Re-running replaces this week's review rather than adding another.
    assert len(client.post("/api/weekly-reviews/generate") and client.get("/api/weekly-reviews").json()) == 1

    async def broken(*args, **kwargs):
        raise RuntimeError("model down")

    monkeypatch.setattr(ai, "complete", broken)
    fallback = client.post("/api/weekly-reviews/generate").json()["content"]
    assert "Georgy Girl" in fallback["note"] and "Bravado Score" in fallback["decision"]
    assert weekly_review.is_due(datetime(2026, 11, 6, 16, 0)) and not weekly_review.is_due(datetime(2026, 11, 6, 15, 0))
    assert not weekly_review.is_due(datetime(2026, 11, 9, 16, 0))
    assert db.exec(select(Nudge).where(Nudge.kind == "weekly_review")).first() is None


def test_workback_spreads_steps_before_the_deadline_around_busy_time(client, db, monkeypatch):
    from app.models import Opportunity
    monkeypatch.setenv("WORKDAYS", "1,2,3,4,5,6,7")
    deadline = crew_life.local_today(db) + timedelta(days=10)
    opportunity = client.post("/api/opportunities", json={"title": "JETS 2027", "deadline": deadline.isoformat(), "description": "Pitch and showreel required.", "pipeline_stage": "interested"}).json()

    async def fake(member, messages, tool_schemas=None, force_tool=None):
        return ai.Completion('{"steps": [{"title": "Cut the showreel", "minutes": 120}, {"title": "Write the pitch", "minutes": 90}, {"title": "Final check and submit", "minutes": 30}]}', [], "ollama", "qwen3.5:9b")

    monkeypatch.setattr(ai, "complete", fake)
    from app import workback
    drafted = []

    async def no_draft(opportunity_id):
        drafted.append(opportunity_id)

    monkeypatch.setattr(workback, "draft_pitch_if_missing", no_draft)
    plan = client.post(f"/api/opportunities/{opportunity['id']}/workback")
    assert plan.status_code == 200, plan.text
    blocks = plan.json()["blocks"]
    assert [block["title"].split(": ")[1] for block in blocks] == ["Cut the showreel", "Write the pitch", "Final check and submit"]
    starts = [block["start_at"] for block in blocks]
    assert starts == sorted(starts) and starts[-1][:10] <= deadline.isoformat()
    assert drafted == [opportunity["id"]]
    # Proposed only: the calendar is untouched until the blocks are approved.
    assert db.exec(select(CalendarEvent)).first() is None

    again = client.post(f"/api/opportunities/{opportunity['id']}/workback").json()
    assert len(db.exec(select(ProposedBlock).where(ProposedBlock.status == "proposed")).all()) == len(again["blocks"])
    approved = client.post(f"/api/planning/batches/{again['batch']}/approve", json={"block_ids": [again["blocks"][0]["id"]]}).json()
    assert approved["approved"] == [again["blocks"][0]["id"]]
    assert db.exec(select(CalendarEvent)).one().title.endswith("Cut the showreel")

    no_date = client.post("/api/opportunities", json={"title": "Open call"}).json()
    refused = client.post(f"/api/opportunities/{no_date['id']}/workback")
    assert refused.status_code == 422 and "closing date" in refused.json()["detail"]
    assert db.get(Opportunity, no_date["id"]) is not None


def test_quick_responses_change_the_real_records(client, db):
    from app.models import Invoice, Nudge, Opportunity, ProjectTask, ReceivedIncome
    today = crew_life.local_today(db)
    task = ProjectTask(project_id=1, title="Score V1", status="todo", due_date=today)
    opportunity = Opportunity(title="Grant", pipeline_stage="new")
    invoice = Invoice(project_id=1, title="Deposit", amount_cents=50000, status="sent", due_on=today - timedelta(days=3))
    commitment = Commitment(title="Cue sheet", for_date=today)
    db.add_all([task, opportunity, invoice, commitment])
    db.commit()
    nudges = {name: Nudge(title=name, message="m", kind=kind, source_key=key) for name, kind, key in [
        ("task", "task_deadline", f"task-deadline-1-{task.id}-{today}"), ("opp", "opportunity_urgent", f"opportunity-urgent-{opportunity.id}"),
        ("inv", "follow_up", f"follow-up-invoice-{invoice.id}-w"), ("check", "crew_review", "crew-review-1-x-evening"), ("cal", "calendar_event", "calendar-event-1")]}
    db.add_all(nudges.values())
    db.commit()

    def respond(name, action):
        response = client.post(f"/api/nudges/{nudges[name].id}/quick", json={"action": action})
        assert response.status_code == 200, response.text
        return response.json()

    labels = [item["label"] for item in client.get(f"/api/nudges/{nudges['task'].id}/quick").json()["actions"]]
    assert labels == ["Done", "Move to tomorrow", "Later today", "Got it"]
    respond("task", "task_tomorrow")
    db.refresh(task)
    assert task.due_date == today + timedelta(days=1) and task.status == "todo"
    respond("opp", "opportunity_interested")
    db.refresh(opportunity)
    assert opportunity.pipeline_stage == "interested"
    respond("inv", "invoice_paid")
    db.refresh(invoice)
    assert invoice.status == "paid" and db.exec(select(ReceivedIncome)).one().amount_cents == 50000

    options = client.get(f"/api/nudges/{nudges['check'].id}/quick").json()
    assert options["commitments"][0]["title"] == "Cue sheet"
    assert respond("check", f"commitment_{commitment.id}_done")["options"]["status"] == "acted"
    db.refresh(commitment)
    assert commitment.status == "done"

    assert respond("cal", "snooze")["options"]["status"] == "snoozed"
    bad = client.post(f"/api/nudges/{nudges['cal'].id}/quick", json={"action": "delete_everything"})
    assert bad.status_code == 409


def test_notifications_offer_buttons_and_the_one_tap_screen(db):
    from app import quick_actions
    from app.models import Nudge, ProjectTask
    task = ProjectTask(project_id=1, title="Score V1", status="todo")
    db.add(task)
    db.commit()
    specific = Nudge(title="t", message="m", kind="task_deadline", source_key=f"task-deadline-1-{task.id}-2026-11-05")
    generic = Nudge(title="t", message="m", kind="stale", source_key="stale-1-w")
    assert [item["title"] for item in quick_actions.push_buttons(db, specific)] == ["Done", "Move to tomorrow"]
    assert quick_actions.has_specific_response(db, specific) and not quick_actions.has_specific_response(db, generic)
    assert [item["action"] for item in quick_actions.push_buttons(db, generic)] == ["snooze", "dismiss"]


def test_share_sheet_files_a_call_out_in_new_with_its_own_key(client, db, monkeypatch):
    import asyncio
    from app import capture
    from app.models import Nudge, Opportunity
    url = "https://example.org/jets"
    assert client.post("/api/capture", json={"url": url}).status_code == 401
    assert client.post("/api/capture", json={"url": url}, headers={"Authorization": "Bearer wrong"}).status_code == 401
    token = client.post("/api/capture/token").json()["token"]
    assert db.get(common.NotificationSettings, 1).capture_token_hash != token and client.get("/api/capture/status").json()["enabled"]

    processed = []

    async def queue(found_url, text):
        processed.append((found_url, text))

    monkeypatch.setattr(capture, "process", queue)
    headers = {"Authorization": f"Bearer {token}"}
    accepted = client.post("/api/capture", json={"text": f"Worth a look {url}."}, headers=headers)
    assert accepted.status_code == 202 and processed == [(url, f"Worth a look {url}.")]
    assert client.post("/api/capture", json={"text": "   "}, headers=headers).status_code == 422
    assert capture.split_input("", url) == (url, "")

    async def fake(member, messages, tool_schemas=None, force_tool=None):
        return ai.Completion('{"title": "JETS 2027", "opportunity_type": "other", "deadline": "2026-11-13", "description": "Composer pitch program."}', [], "ollama", "qwen3.5:9b")

    monkeypatch.setattr(ai, "complete", fake)
    pasted = "JETS 2027 is open for composers. Applications close 13 November. Pitch required."
    real_process = capture._process
    first = asyncio.run(real_process(db, "", pasted))
    saved = db.exec(select(Opportunity)).one()
    assert (saved.title, saved.pipeline_stage, saved.deadline) == ("JETS 2027", "new", date(2026, 11, 13))
    nudge = db.get(Nudge, first)
    assert nudge.title == "Added to your pipeline: JETS 2027" and nudge.source_key.startswith(f"capture-{saved.id}-")
    second = db.get(Nudge, asyncio.run(real_process(db, "", pasted)))
    assert second.title.startswith("Already in your pipeline") and len(db.exec(select(Opportunity)).all()) == 1

    async def broken(*args, **kwargs):
        raise RuntimeError("model down")

    monkeypatch.setattr(ai, "complete", broken)
    failed = db.get(Nudge, asyncio.run(real_process(db, "", "Another call-out that can't be read right now, sadly.")))
    assert failed.title == "I couldn't read what you shared" and len(db.exec(select(Opportunity)).all()) == 1

    client.delete("/api/capture/token")
    assert client.post("/api/capture", json={"url": url}, headers=headers).status_code == 401
