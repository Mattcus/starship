"""The crew sees the conversation, the right records and the right teammate, and doesn't claim changes it didn't make."""
import asyncio
from datetime import date, datetime, timedelta, timezone

from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine, select

from app import ai, approvals, crew_life, team_chat, tools
from app.models import CrewMember, Opportunity, Project, TeamChatMessage


def make_session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    return Session(engine)


def crew(session):
    members = [CrewMember(name="Clara", role="Publicist"), CrewMember(name="Eleanor", role="Execution"),
               CrewMember(name="Maya", role="Wellbeing, career and money")]
    session.add_all(members)
    session.commit()
    return members


def test_follow_up_keeps_the_conversation_and_goes_to_the_last_speaker(monkeypatch):
    with make_session() as db:
        crew(db)
        db.add(Project(title="Georgy Girl", status="active", priority="high", deadline=date(2026, 11, 21)))
        db.add(TeamChatMessage(role="user", speaker="You", content="Georgy Girl opens on the 6th."))
        db.add(TeamChatMessage(role="assistant", speaker="Eleanor", content="Then the show comes first this week."))
        db.add(TeamChatMessage(role="assistant", speaker="The Bridge", content="NAME: legacy placeholder"))
        db.commit()
        observed = {}

        async def fake_complete(member, messages, tool_schemas=None, force_tool=None):
            observed["member"], observed["messages"] = member.name, messages
            return ai.Completion("Good luck tonight.", [], "ollama", "qwen3.5:9b")

        monkeypatch.setattr(ai, "complete", fake_complete)
        # "tonight" used to drop the whole history, losing which show this was.
        asyncio.run(team_chat.send_message(db, "Tech rehearsal is tonight"))
        turns = [message["content"] for message in observed["messages"][1:]]
        assert observed["member"] == "Eleanor"
        assert turns == ["Georgy Girl opens on the 6th.", "Eleanor: Then the show comes first this week.", "Tech rehearsal is tonight"]
        assert "GROUND RULES" in observed["messages"][0]["content"]


def test_deadlines_carry_a_day_count():
    assert tools._deadline_label(date(2026, 11, 6), date(2026, 11, 1)) == "Fri 06 Nov 2026 (in 5 days)"
    assert tools._deadline_label(date(2026, 11, 2), date(2026, 11, 1)).endswith("(tomorrow)")
    assert tools._deadline_label(date(2026, 10, 30), date(2026, 11, 1)).endswith("(2 days ago)")
    assert tools._deadline_label(None, date(2026, 11, 1)) == "none"


def test_add_opportunity_is_an_approval_that_credits_the_crew_member():
    with make_session() as db:
        proposal = approvals.build_proposal(db, "add_opportunity", {
            "title": "JETS 2027 Berlin", "organisation": "AGSC", "deadline": "2026-11-13",
            "summary": "Composer pitch and networking program.", "recommended_by": "Maya"})
        assert proposal["summary"] == "Add opportunity to interested: JETS 2027 Berlin, closes 13 Nov"
        assert db.exec(select(Opportunity)).first() is None
        approvals.apply_action(db, proposal["action"])
        saved = db.exec(select(Opportunity)).one()
        assert (saved.pipeline_stage, saved.recommended_by, saved.deadline) == ("interested", "Maya", date(2026, 11, 13))
        again = approvals.build_proposal(db, "add_opportunity", {"title": "JETS 2027 Berlin"})
        assert "already in the pipeline" in again["error"]


def test_reply_claiming_an_unmade_change_is_rewritten(monkeypatch):
    member = CrewMember(name="Clara")
    calls = []

    async def fake_complete(member, messages, tool_schemas=None, force_tool=None):
        calls.append(messages[-1]["content"])
        return ai.Completion("Happy to propose removing it; shall I?", [], "ollama", "qwen3.5:9b")

    monkeypatch.setattr(ai, "complete", fake_complete)
    assert asyncio.run(crew_life.keep_reply_honest(member, [], "Sounds good, talk soon.")) == "Sounds good, talk soon."
    assert calls == []
    assert asyncio.run(crew_life.keep_reply_honest(member, [], "I've removed Georgy Girl from the pipeline.")) == \
        "Happy to propose removing it; shall I?"
    assert "no tool was called" in calls[0]


def test_reply_cleanup_strips_name_prefixes_and_stray_bold():
    assert crew_life.clean_reply("Eleanor\n\nUnderstood.", "Eleanor") == "Understood."
    assert crew_life.clean_reply("**Clara:** Hi there", "Clara") == "Hi there"
    assert crew_life.clean_reply("**  That is big", "Clara") == "That is big"
    assert crew_life.clean_reply("Clara is on it with **bold**", "Clara") == "Clara is on it with **bold**"


def test_tool_history_is_sent_to_ollama_in_native_shape():
    native = ai._native_messages([
        {"role": "assistant", "content": None, "tool_calls": [
            {"id": "1", "type": "function", "function": {"name": "list_projects", "arguments": "{\"a\": 1}"}}]},
        {"role": "tool", "tool_call_id": "1", "content": "[]"},
    ])
    assert native[0] == {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "list_projects", "arguments": {"a": 1}}}]}
    assert native[1] == {"role": "tool", "content": "[]"}


def test_recent_history_skips_old_turns_and_clips_long_ones():
    old = datetime.now(timezone.utc) - timedelta(days=3)
    messages = [TeamChatMessage(role="user", speaker="You", content="from last week", created_at=old),
                TeamChatMessage(role="assistant", speaker="Maya", content="x" * 2000),
                TeamChatMessage(role="user", speaker="You", content="now")]
    turns = team_chat._recent_history(messages)
    assert len(turns) == 1 and turns[0]["content"].startswith("Maya: xxx") and turns[0]["content"].endswith(" …")


def test_chat_uses_claude_within_budget_and_falls_back_locally_with_a_label(monkeypatch):
    from app import chat_model
    from app.models import ClaudeUsage, NotificationSettings
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("STARSHIP_PREVIEW", "false")
    calls = []

    async def fake_claude(model, messages, tool_schemas, timeout, max_output, force_tool=None):
        calls.append(("claude", force_tool))
        return ai.Completion("From Claude", [], "claude", model, 10000, 500)

    async def fake_local(member, messages, tool_schemas=None, force_tool=None):
        calls.append(("local", force_tool))
        return ai.Completion("From Qwen", [], "ollama", "qwen3.5:9b")

    monkeypatch.setattr(ai, "claude_chat", fake_claude)
    monkeypatch.setattr(ai, "complete", fake_local)
    with make_session() as db:
        member = CrewMember(name="Eleanor")
        messages = [{"role": "system", "content": "rules"}, {"role": "user", "content": "hi"}]
        first = asyncio.run(chat_model.complete(db, member, messages, []))
        assert (first.provider, first.model) == ("claude", "claude-sonnet-5-5")
        usage = db.exec(select(ClaudeUsage)).one()
        assert usage.status == "succeeded" and usage.reserved_usd == 0 and round(usage.cost_usd, 4) == 0.025

        monkeypatch.setenv("ANTHROPIC_MONTHLY_SPEND_LIMIT_USD", "0.03")
        capped = asyncio.run(chat_model.complete(db, member, messages, []))
        assert capped.model == "qwen3.5:9b · Claude limit reached"

        settings = db.get(NotificationSettings, 1)
        settings.chat_model = "local"
        db.add(settings)
        db.commit()
        local = asyncio.run(chat_model.complete(db, member, messages, []))
        assert local.model == "qwen3.5:9b"
        assert [kind for kind, _ in calls] == ["claude", "local", "local"]


def test_tool_turns_translate_to_anthropic_messages():
    system, messages = ai._anthropic_messages([
        {"role": "system", "content": "rules"},
        {"role": "assistant", "content": "Eleanor: earlier"},
        {"role": "user", "content": "list them"},
        {"role": "assistant", "content": None, "tool_calls": [
            {"id": "call.1", "type": "function", "function": {"name": "list_projects", "arguments": "{}"}}]},
        {"role": "tool", "tool_call_id": "call.1", "content": "[]"},
    ])
    assert system == "rules"
    assert [m["role"] for m in messages] == ["user", "assistant", "user", "assistant", "user"]
    assert messages[3]["content"][0] == {"type": "tool_use", "id": "call_1", "name": "list_projects", "input": {}}
    assert messages[4]["content"][0] == {"type": "tool_result", "tool_use_id": "call_1", "content": "[]"}


def test_a_day_plan_mentioning_an_overview_still_reaches_the_model(monkeypatch):
    plan = ("Good Morning crew, today my priorities are to work on the Bravado Score, starting from scratch after a "
            "meeting with the director and receiving picture lock. Then we'll have a quick at-home overview of Georgy "
            "Girl, going over entrances and exits and lighting up my lines. Then it's off to the theatre for another "
            "dress rehearsal in the evening.")
    with make_session() as db:
        crew(db)
        db.add_all([Project(title="Bravado Score", status="active"), Project(title="Georgy Girl", status="active")])
        db.commit()
        assert team_chat._current_project_overview(db, plan) is None
        assert team_chat._current_project_overview(db, "We had an overview of Georgy Girl.") is None
        assert team_chat._current_project_overview(db, "Can you give me an overview of Georgy Girl?").startswith(
            "Current Starship record for Georgy Girl")

        monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
        monkeypatch.setenv("STARSHIP_PREVIEW", "false")
        assert team_chat._current_project_overview(db, "Can you give me an overview of Georgy Girl?") is None

        async def fake_claude(model, messages, tool_schemas, timeout, max_output, force_tool=None):
            return ai.Completion("Big day. Bravado first while you're fresh.", [], "claude", model, 3000, 50)

        monkeypatch.setattr(ai, "claude_chat", fake_claude)
        messages = asyncio.run(team_chat.send_message(db, plan))
        assert (messages[-1].content, messages[-1].provider) == ("Big day. Bravado first while you're fresh.", "claude")


def _api_client(db, monkeypatch):
    from fastapi.testclient import TestClient
    from app.api import common
    from app.main import app
    monkeypatch.setitem(app.dependency_overrides, common.session_dep, lambda: db)
    monkeypatch.setitem(app.dependency_overrides, common.require_auth, lambda: None)
    return TestClient(app, raise_server_exceptions=False)


def test_extracted_opportunity_with_dates_saves_and_can_be_edited(monkeypatch):
    from app import opportunity_service

    async def fake_complete(member, messages, tool_schemas=None, force_tool=None):
        return ai.Completion('{"opportunity_type": "Grant", "title": "JETS 2027", "description": null, "deadline": "2026-11-13", '
                             '"event_date": "TBC", "fit_score": 9, "notes": null}', [], "ollama", "qwen3.5:9b")

    monkeypatch.setattr(ai, "complete", fake_complete)
    with make_session() as db:
        crew(db)
        client = _api_client(db, monkeypatch)
        draft = client.post("/api/opportunities/extract", json={"source_url": "", "source_text": "JETS call-out"}).json()
        assert (draft["deadline"], draft["event_date"], draft["fit_score"]) == ("2026-11-13", None, None)
        assert (draft["description"], draft["opportunity_type"]) == ("", "other")

        # The form posts the draft on top of its empty fields, then sends the whole record back when edited.
        saved = client.post("/api/opportunities", json={"pipeline_stage": "new", "contact_id": None, "project_id": None, **draft})
        assert saved.status_code == 201, saved.text
        record = saved.json()
        assert record["deadline"] == "2026-11-13"
        edited = client.patch(f"/api/opportunities/{record['id']}", json={**record, "event_date": "2027-02-01", "notes": "Pitching"})
        assert edited.status_code == 200, edited.text
        assert (edited.json()["event_date"], edited.json()["notes"]) == ("2027-02-01", "Pitching")

        bad = client.post("/api/opportunities", json={"title": "Bad date", "deadline": "soon"})
        assert (bad.status_code, bad.json()["detail"]) == (422, "Opportunity dates must use YYYY-MM-DD format")
        assert client.post("/api/opportunities", json={"title": "Still fine", "deadline": ""}).status_code == 201


def test_contact_last_contacted_saves_and_edits(monkeypatch):
    with make_session() as db:
        client = _api_client(db, monkeypatch)
        saved = client.post("/api/contacts", json={"name": "Ana", "last_contacted": "2026-10-01"})
        assert saved.status_code == 201, saved.text
        record = saved.json()
        edited = client.patch(f"/api/contacts/{record['id']}", json={**record, "last_contacted": "2026-11-01"})
        assert edited.status_code == 200, edited.text
        assert edited.json()["last_contacted"].startswith("2026-11-01")


def test_the_write_calendar_is_always_read_and_new_events_show_at_once(monkeypatch):
    import sys
    import types
    from app import calendar_service
    from app.models import CalendarEvent, ProposedBlock

    class FakeCalendar:
        def __init__(self, name):
            self.name, self.url = name, f"https://cal/{name}"

        def get_display_name(self):
            return self.name

    available = [FakeCalendar("Personal"), FakeCalendar("BRX"), FakeCalendar("STARSHIP")]

    class FakeClient:
        def __init__(self, **kwargs):
            pass

        def principal(self):
            return types.SimpleNamespace(get_calendars=lambda: available)

    monkeypatch.setitem(sys.modules, "caldav", types.SimpleNamespace(DAVClient=FakeClient))
    monkeypatch.setenv("CALDAV_USERNAME", "someone")
    monkeypatch.setenv("CALDAV_PASSWORD", "app-password")
    monkeypatch.setenv("CALDAV_WRITE_CALENDAR_NAME", "STARSHIP")
    monkeypatch.setenv("CALDAV_READ_CALENDAR_NAMES", "Personal, BRX")
    assert [item.name for item in calendar_service._calendars()[1]] == ["Personal", "BRX", "STARSHIP"]
    monkeypatch.setenv("CALDAV_READ_CALENDAR_NAMES", "Personal, starship")
    assert [item.name for item in calendar_service._calendars()[1]] == ["Personal", "STARSHIP"]

    start = datetime(2026, 11, 7, 23, 0, tzinfo=timezone.utc)
    end = start + timedelta(hours=2)
    with make_session() as db:
        calendar_service.remember_created_event(db, ProposedBlock(title="JETS draft", start_at=start, end_at=end, reason="Application"), "uid-1")
        db.commit()
        shown = db.exec(select(CalendarEvent)).one()
        assert (shown.title, shown.calendar_name, shown.uid) == ("JETS draft", "STARSHIP", "uid-1")

        # The next sync swaps the instant copy for the real event rather than doubling it.
        real = {"external_key": f"https://cal/STARSHIP/uid-1/{start.isoformat()}", "uid": "uid-1", "calendar_url": "https://cal/STARSHIP",
                "calendar_name": "STARSHIP", "calendar_color": "#ff0000", "title": "JETS draft", "description": "", "start_at": start,
                "end_at": end, "all_day": False}
        monkeypatch.setattr(calendar_service, "fetch_events", lambda a, b, read=None: ("STARSHIP", [real]))
        asyncio.run(calendar_service.sync_cached_calendar(db, start - timedelta(days=1), end + timedelta(days=1)))
        synced = db.exec(select(CalendarEvent)).one()
        assert (synced.external_key, synced.calendar_color) == (real["external_key"], "#ff0000")


def test_claude_requests_never_force_a_tool(monkeypatch):
    """Current Claude models answer a forced tool_choice with a 400, which silently sent those turns to the local model."""
    import httpx
    sent = {}

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"content": [{"type": "tool_use", "id": "t1", "name": "plan_day", "input": {"reply": "ok"}}], "usage": {"input_tokens": 1, "output_tokens": 1}}

    class FakeClient:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def post(self, url, headers=None, json=None):
            sent.update(json)
            return FakeResponse()

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    completion = asyncio.run(ai.claude_chat("claude-sonnet-5-5", [{"role": "system", "content": "rules"}, {"role": "user", "content": "hi"}],
                                            ai.TOOLS, httpx.Timeout(5), 100, "plan_day"))
    assert "tool_choice" not in sent and sent["system"].startswith("rules") and "plan_day" in sent["system"]
    assert completion.tool_calls[0]["name"] == "plan_day"
