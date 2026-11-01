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
