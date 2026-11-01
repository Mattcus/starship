import asyncio
import json
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlmodel import SQLModel, Session, create_engine, select

from app import ai, calendar_service
from app.crew_chat import member_permissions, resolve_approval, send_message
from app.models import CalendarEvent, ChatMessage, ChatThread, CrewMember, Project, ProjectTask, ProposedBlock, TeamChatMessage
from app import main, team_chat
from app.team_chat import _roundtable_messages


def test_roundtable_normalizes_placeholder_and_preserves_named_speakers():
    crew = [CrewMember(name="Eleanor", role="Producer", active=True), CrewMember(name="Clara", role="Publicist", active=True)]
    assert _roundtable_messages("NAME: Here is the weekly overview.", crew) == [
        ("The Bridge", "Here is the weekly overview.")
    ]
    assert _roundtable_messages("Eleanor: Thursday is full.\nThe Bridge: Protect Friday.", crew) == [
        ("Eleanor", "Thursday is full."), ("The Bridge", "Protect Friday.")
    ]
    assert _roundtable_messages("NAME: Clara — Here is the press angle.", crew) == [
        ("Clara", "Here is the press angle.")
    ]


def test_calendar_ai_context_has_local_weekday_and_time():
    # 22:00 UTC on Oct 28 is 09:00 AEDT on Thursday Oct 29 in Melbourne.
    start = datetime(2026, 10, 28, 22, 0, tzinfo=timezone.utc)
    fields = calendar_service.event_time_fields(start, start + timedelta(hours=1))
    assert fields["local_date"] == "2026-10-29"
    assert fields["weekday"] == "Thursday"
    assert fields["start_at"].endswith("+11:00")
    assert fields["utc_start_at"].endswith("+00:00")


def test_directly_addressed_crew_member_uses_her_remit_and_speaker(monkeypatch):
    with make_session() as db:
        clara = CrewMember(name="Clara", role="Publicist and marketing manager",
                           description="Leads publicity and release marketing.",
                           personality="Perceptive and grounded.")
        maya = CrewMember(name="Maya", role="Wellbeing and career advisor",
                           description="Protects wellbeing and capacity.")
        db.add_all([clara, maya])
        db.add(TeamChatMessage(role="assistant", speaker="The Bridge",
                               content="NAME: Busy blocks include BRX and JetLance; consider rest."))
        db.commit()
        observed = {}

        async def fake_complete(member, messages, tool_schemas=None, force_tool=None):
            observed["member"] = member.name
            observed["messages"] = messages
            return ai.Completion("The Bridge: For Flammington, choose one finished asset to pitch to an indie-game outlet.",
                                 [], "ollama", "qwen3.5:9b")

        monkeypatch.setattr(ai, "complete", fake_complete)
        messages = asyncio.run(team_chat.send_message(db, "Clara, any advice from you right now?", "roundtable"))
        reply = messages[-1]
        assert observed["member"] == "Clara"
        assert "personal and Flammington Studios publicist" in observed["messages"][0]["content"]
        assert "wellbeing, household scheduling" in observed["messages"][0]["content"]
        assert len(observed["messages"]) == 2
        assert observed["messages"][1]["content"] == "Clara, any advice from you right now?"
        assert reply.speaker == "Clara"
        assert reply.content == "For Flammington, choose one finished asset to pitch to an indie-game outlet."


def test_main_chat_understands_member_self_reference(monkeypatch):
    with make_session() as db:
        eleanor = CrewMember(name="Eleanor", role="Production and execution director",
                             description="Owns project plans and next actions.")
        db.add(eleanor)
        db.commit()
        observed = {}

        async def fake_complete(member, messages, tool_schemas=None, force_tool=None):
            observed["member"] = member.name
            observed["system"] = messages[0]["content"]
            return ai.Completion("NAME: Eleanor — I'm here and ready to help you turn the important work into a clear next step.",
                                 [], "ollama", "qwen3.5:9b")

        monkeypatch.setattr(ai, "complete", fake_complete)
        messages = asyncio.run(team_chat.send_message(db, "Eleanor how about you?", "roundtable"))
        reply = messages[-1]
        assert observed["member"] == "Eleanor"
        assert "Never look up your own name as a contact" in observed["system"]
        assert reply.speaker == "Eleanor"
        assert reply.content == "I'm here and ready to help you turn the important work into a clear next step."


def make_session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    return Session(engine)


def test_explicit_write_requests_select_the_matching_tool():
    assert ai.requested_action_tool("Please change JetLance's priority to high", project_names=["JetLance"]) == "update_project"
    assert ai.requested_action_tool("Make JetLance high priority", project_names=["JetLance"]) == "update_project"
    assert ai.requested_action_tool("Can you give me an update on JetLance?", project_names=["JetLance"]) is None
    assert ai.requested_action_tool("Mark the launch plan blocked", project_names=["Plan the launch"]) == "update_project"
    assert ai.requested_action_tool("Add a task to JetLance to polish the opening") == "create_project_task"
    assert ai.requested_action_tool("What tasks are open for JetLance?") is None
    assert not ai.project_intake_is_complete("I want to start a new project.")
    assert ai.project_intake_is_complete("Create a project named Starship. It is finite, done means a playable prototype, no deadline, medium priority.")


def test_ollama_explicit_action_offers_only_the_matching_tool(monkeypatch):
    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"message": {"content": "", "tool_calls": []}}

    class FakeClient:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, _url, *, json):
            captured.update(json)
            return FakeResponse()

    monkeypatch.setattr(ai.httpx, "AsyncClient", FakeClient)
    asyncio.run(ai._call_ollama("http://ollama", "qwen3.5:9b", [{"role": "system", "content": "Live project data."}],
                                ai.httpx.Timeout(1), ai.TOOLS, force_tool="update_project"))
    assert [tool["function"]["name"] for tool in captured["tools"]] == ["update_project"]
    assert "must call the update_project function" in captured["messages"][0]["content"]
    assert "tool_choice" not in captured
    assert captured["options"]["num_ctx"] >= 16384
    assert captured["think"] is False


def test_project_change_is_applied_only_after_approval():
    with make_session() as db:
        project = Project(title="Plan the launch", status="idea")
        member = CrewMember(name="Mira")
        db.add(project)
        db.add(member)
        db.commit()
        db.refresh(project)
        db.refresh(member)
        thread = ChatThread(member_id=member.id, title="Chat with Mira")
        db.add(thread)
        db.commit()
        db.refresh(thread)
        proposal = ChatMessage(
            thread_id=thread.id,
            role="assistant",
            content="Update project: Plan the launch",
            approval_action=json.dumps({"tool": "update_project", "arguments": {"project_id": project.id, "changes": {"status": "blocked"}}}),
            approval_status="pending",
        )
        db.add(proposal)
        db.commit()
        db.refresh(proposal)

        approved = resolve_approval(db, proposal, True)
        db.refresh(project)
        assert approved.approval_status == "approved"
        assert project.status == "blocked"


def test_rejected_proposal_leaves_project_unchanged():
    with make_session() as db:
        project = Project(title="Plan the launch", status="idea")
        member = CrewMember(name="Mira")
        db.add(project)
        db.add(member)
        db.commit()
        db.refresh(project)
        db.refresh(member)
        thread = ChatThread(member_id=member.id, title="Chat with Mira")
        db.add(thread)
        db.commit()
        db.refresh(thread)
        proposal = ChatMessage(
            thread_id=thread.id,
            role="assistant",
            content="Update project: Plan the launch",
            approval_action=json.dumps({"tool": "update_project", "arguments": {"project_id": project.id, "changes": {"status": "blocked"}}}),
            approval_status="pending",
        )
        db.add(proposal)
        db.commit()
        db.refresh(proposal)

        rejected = resolve_approval(db, proposal, False)
        db.refresh(project)
        assert rejected.approval_status == "rejected"
        assert project.status == "idea"


def test_chat_tool_update_waits_for_approval(monkeypatch):
    with make_session() as db:
        project = Project(title="Plan the launch", status="idea")
        member = CrewMember(name="Mira", role="Navigator")
        db.add(project)
        db.add(member)
        db.commit()
        db.refresh(project)
        db.refresh(member)
        thread = ChatThread(member_id=member.id, title="Chat with Mira")
        db.add(thread)
        db.commit()
        db.refresh(thread)
        calls = 0

        async def fake_complete(_member, _messages, tool_schemas=None, force_tool=None):
            nonlocal calls
            calls += 1
            if calls == 1:
                assert force_tool == "update_project"
                return ai.Completion("", [{"id": "tool-1", "name": "update_project", "arguments": {"project_id": project.id, "changes": {"status": "blocked"}}}], "ollama", "qwen3.5:9b")
            return ai.Completion("I proposed that update for your approval.", [], "ollama", "qwen3.5:9b")

        monkeypatch.setattr(ai, "complete", fake_complete)
        messages = asyncio.run(send_message(db, member, thread, "Change the status of the launch plan to blocked"))
        db.refresh(project)
        proposal = next(message for message in messages if message.approval_action)
        assert proposal.approval_status == "pending"
        assert project.status == "idea"
        resolve_approval(db, proposal, True)
        db.refresh(project)
        assert project.status == "blocked"


def test_private_chat_can_gather_project_details_then_create_through_approval(monkeypatch):
    with make_session() as db:
        member = CrewMember(name="Eleanor", role="Production and execution director")
        db.add(member)
        db.commit()
        db.refresh(member)
        thread = ChatThread(member_id=member.id, title="Chat with Eleanor")
        db.add(thread)
        db.commit()
        db.refresh(thread)
        calls = 0

        async def fake_complete(_member, messages, tool_schemas=None, force_tool=None):
            nonlocal calls
            calls += 1
            assert force_tool is None  # Intake can ask questions before creating a proposal.
            create_schema = next(tool["function"] for tool in tool_schemas if tool["function"]["name"] == "create_project")
            assert {"deadline_status", "scope_status"} <= set(create_schema["parameters"]["properties"])
            if calls == 1:
                return ai.Completion("What should count as finished, and is there a deadline or is the work open-ended?", [], "ollama", "qwen3.5:9b")
            assert any(item.get("role") == "assistant" and "What should count as finished" in item.get("content", "") for item in messages)
            if calls == 2:
                return ai.Completion("", [{"id": "create-project", "name": "create_project", "arguments": {
                    "title": "Starship Launch", "description": "Finish line: a playable prototype.",
                    "type": "finite", "priority": "medium", "deadline": None,
                    "deadline_status": "no_deadline", "scope_status": "defined",
                }}], "ollama", "qwen3.5:9b")
            return ai.Completion("I drafted the project with the confirmed finish line and no deadline. Please review the proposal.", [], "ollama", "qwen3.5:9b")

        monkeypatch.setattr(ai, "complete", fake_complete)
        first = asyncio.run(send_message(db, member, thread, "I want to start a new project."))
        assert not any(message.approval_action for message in first)
        assert "deadline" in first[-1].content.lower()

        messages = asyncio.run(send_message(
            db, member, thread,
            "For the project, call it Starship Launch. It is finite, and done means a playable prototype. No deadline; medium priority.",
        ))
        proposal = next(message for message in messages if message.approval_action)
        assert proposal.approval_status == "pending"
        assert db.exec(select(Project)).all() == []
        action = json.loads(proposal.approval_action)
        assert action["arguments"]["deadline_status"] == "no_deadline"
        assert action["arguments"]["scope_status"] == "defined"

        resolve_approval(db, proposal, True)
        project = db.exec(select(Project)).one()
        assert project.title == "Starship Launch"
        assert project.deadline_status == "no_deadline"
        assert project.scope_status == "defined"


def test_private_chat_short_approval_reply_applies_one_pending_project_proposal():
    with make_session() as db:
        member = CrewMember(name="Eleanor", role="Producer")
        db.add(member)
        db.commit()
        db.refresh(member)
        thread = ChatThread(member_id=member.id, title="Chat with Eleanor")
        db.add(thread)
        db.commit()
        db.refresh(thread)
        proposal = ChatMessage(
            thread_id=thread.id, role="assistant", content="Proposed project: Launch",
            approval_action=json.dumps({"tool": "create_project", "arguments": {"title": "Launch"}}),
            approval_status="pending",
        )
        db.add(proposal)
        db.commit()

        messages = asyncio.run(send_message(db, member, thread, "approval"))

        db.refresh(proposal)
        assert proposal.approval_status == "approved"
        assert db.exec(select(Project)).one().title == "Launch"
        assert messages[-1].role == "user"


def test_team_chat_short_approval_reply_applies_one_pending_project_proposal():
    with make_session() as db:
        proposal = TeamChatMessage(
            role="assistant", speaker="The Bridge", content="Proposed project: Launch",
            approval_action=json.dumps({"tool": "create_project", "arguments": {"title": "Launch"}}),
            approval_status="pending",
        )
        db.add(proposal)
        db.commit()

        messages = asyncio.run(team_chat.send_message(db, "yes, go ahead"))

        db.refresh(proposal)
        assert proposal.approval_status == "approved"
        assert db.exec(select(Project)).one().title == "Launch"
        assert messages[-1].role == "user"


def test_private_chat_reads_live_project_tasks_and_calendar_events(monkeypatch):
    with make_session() as db:
        member = CrewMember(name="Mira", permissions="legacy_telegram_read,legacy_telegram_write")
        project = Project(title="JetLance", status="active", notes="Current milestone is the vertical slice.")
        db.add(member)
        db.add(project)
        db.commit()
        db.refresh(member)
        db.refresh(project)
        task = ProjectTask(project_id=project.id, title="Polish the opening animation", status="in_progress")
        event_start = datetime.now(timezone.utc) + timedelta(days=1)
        event = CalendarEvent(external_key="calendar-test", uid="calendar-test", calendar_name="Personal",
                              title="Animation review", start_at=event_start,
                              end_at=event_start + timedelta(hours=1))
        db.add(task)
        db.add(event)
        db.commit()
        thread = ChatThread(member_id=member.id, title="Chat with Mira")
        db.add(thread)
        db.commit()
        db.refresh(thread)
        calls = 0
        observed = {}

        async def fake_complete(_member, messages, tool_schemas=None, force_tool=None):
            nonlocal calls
            calls += 1
            if calls == 1:
                observed["system"] = messages[0]["content"]
                observed["tools"] = {item["function"]["name"] for item in tool_schemas}
                return ai.Completion("", [{"id": "calendar-call", "name": "list_calendar_events",
                                           "arguments": {"start_date": event_start.astimezone(ZoneInfo("Australia/Melbourne")).date().isoformat(),
                                                         "end_date": event_start.astimezone(ZoneInfo("Australia/Melbourne")).date().isoformat()}}],
                                     "ollama", "qwen3.5:9b")
            observed["tool_result"] = messages[-1]["content"]
            return ai.Completion("The cached calendar and project records are available.", [], "ollama", "qwen3.5:9b")

        monkeypatch.setattr(ai, "complete", fake_complete)
        messages = asyncio.run(send_message(db, member, thread, "What is next on JetLance and when is my review?"))
        assert "JetLance" in observed["system"]
        assert "Current milestone is the vertical slice" in observed["system"]
        assert "Polish the opening animation [in_progress]" in observed["system"]
        assert "list_calendar_events" in observed["tools"]
        assert "Animation review" in observed["tool_result"]
        assert messages[-1].content.startswith("The cached calendar")
        assert member_permissions(member) == {"projects.read", "projects.write", "calendar.read", "calendar.write"}


def test_team_chat_receives_workspace_tools_and_proposes_project_changes(monkeypatch):
    with make_session() as db:
        project = Project(title="JetLance", status="active", notes="Current milestone is the vertical slice.")
        member = CrewMember(name="Mira", role="Producer")
        db.add(project)
        db.add(member)
        db.commit()
        db.refresh(project)
        db.refresh(member)
        observed = {}
        calls = 0

        async def fake_complete(_member, messages, tool_schemas=None, force_tool=None):
            nonlocal calls
            calls += 1
            if calls == 1:
                assert force_tool == "update_project"
                observed["system"] = messages[0]["content"]
                observed["tools"] = {item["function"]["name"] for item in tool_schemas}
                return ai.Completion("", [{"id": "project-call", "name": "update_project",
                                            "arguments": {"project_id": project.id, "changes": {"priority": "high"}}}],
                                     "ollama", "qwen3.5:9b")
            observed["tool_result"] = messages[-1]["content"]
            return ai.Completion("I proposed the priority change for approval.", [], "ollama", "qwen3.5:9b")

        monkeypatch.setattr(ai, "complete", fake_complete)
        messages = asyncio.run(team_chat.send_message(db, "Make JetLance high priority"))
        assert "Current milestone is the vertical slice" in observed["system"]
        assert {"list_projects", "list_project_tasks", "list_calendar_events", "update_project", "create_crew_member"} <= observed["tools"]
        proposal = next(message for message in messages if message.approval_action)
        assert proposal.approval_status == "pending"
        action = json.loads(proposal.approval_action)
        assert action["tool"] == "update_project"
        assert action["arguments"]["changes"] == {"priority": "high"}
        assert calls == 1  # The saved proposal is already a complete response.
        db.refresh(project)
        assert project.priority != "high"


def test_team_chat_resolves_project_title_in_structured_tool_call(monkeypatch):
    with make_session() as db:
        project = Project(title="JetLance", status="active", priority="medium")
        member = CrewMember(name="Mira", role="Producer")
        db.add(project)
        db.add(member)
        db.commit()
        db.refresh(project)

        async def fake_complete(_member, _messages, tool_schemas=None, force_tool=None):
            if force_tool:
                return ai.Completion("", [{"id": "project-call", "name": "update_project",
                                            "arguments": {"project_id": "JetLance", "changes": {"priority": "high"}}}],
                                     "ollama", "qwen3.5:9b")
            return ai.Completion("I prepared the change for approval.", [], "ollama", "qwen3.5:9b")

        monkeypatch.setattr(ai, "complete", fake_complete)
        messages = asyncio.run(team_chat.send_message(db, "Make JetLance high priority"))
        proposal = next(message for message in messages if message.approval_action)
        action = json.loads(proposal.approval_action)
        assert proposal.approval_status == "pending"
        assert proposal.content == "Update project: JetLance"
        assert action["arguments"] == {"project_id": project.id, "changes": {"priority": "high"}}
        db.refresh(project)
        assert project.priority == "medium"


def test_team_chat_creates_priority_proposal_when_model_omits_tool_call(monkeypatch):
    with make_session() as db:
        project = Project(title="JetLance", status="active", priority="medium")
        member = CrewMember(name="Mira", role="Producer")
        db.add(project)
        db.add(member)
        db.commit()
        db.refresh(project)
        calls = 0

        async def fake_complete(_member, _messages, tool_schemas=None, force_tool=None):
            nonlocal calls
            calls += 1
            if calls == 1:
                return ai.Completion("I will update that.", [], "ollama", "qwen3.5:9b")
            return ai.Completion("I prepared the change for approval.", [], "ollama", "qwen3.5:9b")

        monkeypatch.setattr(ai, "complete", fake_complete)
        messages = asyncio.run(team_chat.send_message(db, "Set JetLance to high priority"))
        proposal = next(message for message in messages if message.approval_action)
        action = json.loads(proposal.approval_action)
        assert proposal.approval_status == "pending"
        assert action["arguments"] == {"project_id": project.id, "changes": {"priority": "high"}}
        db.refresh(project)
        assert project.priority == "medium"


def test_team_chat_project_overview_uses_only_current_starship_record(monkeypatch):
    with make_session() as db:
        project = Project(
            title="JetLance", status="active", priority="high", progress=35,
            description="First game released under Flammington Studios.",
            notes="Current phase: gameplay polish.\n\nPrevious notes: Project not yet created; final direction pending.",
        )
        db.add(project)
        db.commit()

        async def unexpected_model_call(*_args, **_kwargs):
            raise AssertionError("A direct project overview should use the live record without model context.")

        monkeypatch.setattr(ai, "complete", unexpected_model_call)
        messages = asyncio.run(team_chat.send_message(db, "Can you give me an overview of JetLance and its status currently?"))
        answer = messages[-1].content
        assert "Status: active" in answer
        assert "Priority: high" in answer
        assert "Current phase: gameplay polish." in answer
        assert "Project not yet created" not in answer
        assert "none currently recorded in Starship" in answer


def test_team_chat_calendar_proposal_has_inline_approval_and_writes_after_approval(monkeypatch):
    with make_session() as db:
        member = CrewMember(name="Mira", role="Producer")
        db.add(member)
        db.commit()
        calls = 0

        async def fake_complete(_member, _messages, tool_schemas=None, force_tool=None):
            nonlocal calls
            calls += 1
            if calls == 1:
                assert force_tool == "propose_calendar_block"
                return ai.Completion("", [{"id": "calendar-call", "name": "propose_calendar_block",
                    "arguments": {"title": "JetLance session", "start_at": "2026-10-22T18:00:00+11:00",
                                  "end_at": "2026-10-22T19:00:00+11:00", "reason": "Gameplay polish"}}],
                    "ollama", "qwen3.5:9b")
            return ai.Completion("I proposed the session for your approval.", [], "ollama", "qwen3.5:9b")

        monkeypatch.setattr(ai, "complete", fake_complete)
        messages = asyncio.run(team_chat.send_message(db, "Schedule a calendar event for JetLance"))
        card = next(message for message in messages if message.approval_action)
        action = json.loads(card.approval_action)
        block = db.get(ProposedBlock, action["arguments"]["block_id"])
        assert card.approval_status == "pending"
        assert action["tool"] == "approve_calendar_block"
        assert block and block.status == "proposed"

        monkeypatch.setattr(main.calendar_service, "create_event", lambda *args: "icloud-uid")
        resolved = asyncio.run(main._resolve_chat_calendar_action(db, card, True))
        assert resolved.approval_status == "approved"
        db.refresh(block)
        assert block.status == "approved"
        assert block.external_uid == "icloud-uid"


def test_providerless_live_record_reply_is_eligible_for_chat_push():
    messages = [
        TeamChatMessage(role="user", speaker="You", content="Overview JetLance"),
        TeamChatMessage(role="assistant", speaker="The Crew", content="Current Starship record for JetLance\nStatus: active"),
    ]
    assert "Status: active" in main._reply_text_after_user(messages, "Overview JetLance")


def test_team_chat_recovers_printed_tool_call_into_approval_card(monkeypatch):
    with make_session() as db:
        project = Project(title="JetLance", status="active", priority="medium")
        member = CrewMember(name="Mira", role="Producer")
        db.add(project)
        db.add(member)
        db.commit()
        db.refresh(project)
        calls = 0

        async def fake_complete(_member, messages, tool_schemas=None, force_tool=None):
            nonlocal calls
            calls += 1
            if calls == 1:
                assert force_tool == "update_project"
                return ai.Completion('update_project(project_name="JetLance", priority="high")', [], "ollama", "qwen3.5:9b")
            assert '"approval_required": true' in messages[-1]["content"]
            return ai.Completion("I prepared the change for approval.", [], "ollama", "qwen3.5:9b")

        monkeypatch.setattr(ai, "complete", fake_complete)
        messages = asyncio.run(team_chat.send_message(db, "Make JetLance high priority"))
        proposal = next(message for message in messages if message.approval_action)
        assert proposal.approval_status == "pending"
        assert "Update project: JetLance" in proposal.content
        db.refresh(project)
        assert project.priority == "medium"
