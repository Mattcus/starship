import asyncio
import json
from datetime import date, datetime, timedelta, timezone

import httpx
import pytest
from sqlmodel import SQLModel, Session, create_engine, select

from app import ai, deep_reasoning, notifications, proactive, tools
from app import opportunity_intelligence as intelligence
from app.models import (CalendarEvent, ChatMessage, ChatThread, ClaudeUsage, CrewMember, Nudge, Opportunity,
                        OpportunityCandidate, OpportunitySource, Project, ProjectTask)


def make_session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    return Session(engine)


def test_static_route_does_not_serve_files_outside_frontend_build():
    from app import main
    if not main.static_dir.exists():
        pytest.skip("frontend is not built")

    async def fetch(path):
        transport = httpx.ASGITransport(app=main.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://starship") as client:
            return await client.get(path)

    for path in ("/..%2fpackage.json", "/%2e%2e/%2e%2e/backend/.env", "/..%2f..%2fbackend%2fstarship.db"):
        response = asyncio.run(fetch(path))
        assert response.headers["content-type"].startswith("text/html")
        assert "flammington-ship" not in response.text


def test_login_is_rate_limited(monkeypatch):
    from app import main
    monkeypatch.setenv("APP_PASSWORD", "correct horse")
    main._login_failures.clear()

    async def attempt(password):
        transport = httpx.ASGITransport(app=main.app, client=("10.0.0.9", 1234))
        async with httpx.AsyncClient(transport=transport, base_url="http://starship") as client:
            return await client.post("/api/login", json={"password": password})

    assert [asyncio.run(attempt("wrong")).status_code for _ in range(5)] == [401] * 5
    assert asyncio.run(attempt("correct horse")).status_code == 429
    main._login_failures.clear()
    assert asyncio.run(attempt("correct horse")).status_code == 200


def test_due_lower_priority_sources_are_not_starved(monkeypatch):
    session = make_session()
    recent = datetime.now(timezone.utc) - timedelta(hours=1)
    for name, priority, checked in (("High A", 5, recent), ("High B", 5, recent), ("Lower", 4, None)):
        session.add(OpportunitySource(name=name, canonical_url=f"https://example.org/{name.replace(' ', '')}",
                                      priority=priority, last_checked_at=checked))
    session.commit()
    checked_names = []

    async def fake_collect(session, source, **kwargs):
        checked_names.append(source.name)
        return {"source_id": source.id, "state": "verified", "new": 0}

    monkeypatch.setattr(intelligence, "_collect_source", fake_collect)
    asyncio.run(intelligence.collect_due(session, max_sources=2))
    assert checked_names == ["Lower"]


def _source(session):
    source = OpportunitySource(name="Grants", canonical_url="https://grants.example.org/")
    session.add(source)
    session.commit()
    session.refresh(source)
    return source


def test_rejected_candidates_are_not_reanalyzed_until_they_change(monkeypatch):
    session = make_session()
    source = _source(session)
    page = {"text": "A newsletter archive page"}
    calls = []

    async def fake_page(candidate):
        return page["text"]

    async def fake_analyze(*args):
        calls.append(1)
        return {"is_opportunity": False}

    monkeypatch.setattr(intelligence, "_candidate_page", fake_page)
    monkeypatch.setattr(intelligence, "_analyze", fake_analyze)
    candidate = {"title": "Newsletter", "url": "https://grants.example.org/news"}
    now = datetime.now(timezone.utc)
    for _ in range(2):
        asyncio.run(intelligence._process_candidate(session, source, candidate, candidate["url"], "", now, []))
    assert len(calls) == 1
    assert session.exec(select(OpportunityCandidate)).first().outcome == "not_opportunity"
    page["text"] = "Now an actual grant round"
    asyncio.run(intelligence._process_candidate(session, source, candidate, candidate["url"], "", now, []))
    assert len(calls) == 2


def test_loose_model_numbers_do_not_fail_a_candidate(monkeypatch):
    session = make_session()
    source = _source(session)

    async def fake_page(candidate):
        return "Grant details"

    async def fake_analyze(*args):
        return {"is_opportunity": True, "title": "Arts Grant 2027", "confidence": "high",
                "dimensions": {"financial": "4/5", "skills": "80%", "flexibility": None}}

    monkeypatch.setattr(intelligence, "_candidate_page", fake_page)
    monkeypatch.setattr(intelligence, "_analyze", fake_analyze)
    inserted = []
    created = asyncio.run(intelligence._process_candidate(session, source, {"title": "Arts Grant", "url": "https://grants.example.org/a"},
                                                          "https://grants.example.org/a", "", datetime.now(timezone.utc), inserted))
    saved = session.get(Opportunity, inserted[0])
    assert created == 1
    assert saved.confidence == 0
    assert json.loads(saved.score_dimensions)["financial"] == 4


def test_source_changes_keep_user_edits_once_an_opportunity_is_in_progress(monkeypatch):
    session = make_session()
    source = _source(session)
    url = "https://grants.example.org/b"
    session.add(Opportunity(title="My edited title", description="My notes on scope", canonical_url=url, source_url=url,
                            pipeline_stage="applied", deadline=date(2027, 3, 1), source_content_hash="old"))
    session.commit()

    async def fake_page(candidate):
        return "Changed page"

    async def fake_analyze(*args):
        return {"is_opportunity": True, "title": "Scraped title", "summary": "Scraped summary", "deadline": "2027-04-01",
                "confidence": 70, "dimensions": {}}

    monkeypatch.setattr(intelligence, "_candidate_page", fake_page)
    monkeypatch.setattr(intelligence, "_analyze", fake_analyze)
    asyncio.run(intelligence._process_candidate(session, source, {"title": "x", "url": url}, url, "", datetime.now(timezone.utc), []))
    saved = session.exec(select(Opportunity)).one()
    assert (saved.title, saved.description, saved.deadline) == ("My edited title", "My notes on scope", date(2027, 3, 1))
    assert "Source page changed" in saved.notes
    assert saved.confidence == 70


def test_near_duplicate_from_another_link_does_not_rewrite_the_original(monkeypatch):
    session = make_session()
    source = _source(session)
    original = "https://original.example.org/round"
    session.add(Opportunity(title="Regional Screen Development Fund Round Two", canonical_url=original, source_url=original))
    session.commit()

    async def fake_page(candidate):
        return "Mirror page"

    async def fake_analyze(*args):
        return {"is_opportunity": True, "title": "Regional Screen Development Fund Round Two", "dimensions": {}}

    monkeypatch.setattr(intelligence, "_candidate_page", fake_page)
    monkeypatch.setattr(intelligence, "_analyze", fake_analyze)
    mirror = "https://mirror.example.org/item"
    created = asyncio.run(intelligence._process_candidate(session, source, {"title": "x", "url": mirror}, mirror, "", datetime.now(timezone.utc), []))
    saved = session.exec(select(Opportunity)).one()
    assert created == 0
    assert saved.canonical_url == original


def test_crew_review_sends_nothing_when_the_member_declines(monkeypatch):
    session = make_session()
    member = CrewMember(name="Maya", role="Wellbeing")
    session.add(member)
    session.commit()
    session.refresh(member)

    async def declined(*args, **kwargs):
        return ai.Completion('{"should_message": false}', [], "ollama", "test")

    monkeypatch.setattr(ai, "complete", declined)
    assert asyncio.run(proactive.review_member(session, member, "crew-review-1-20261101-morning")) is None
    assert session.exec(select(Nudge)).first() is None


def test_push_links_open_the_related_record():
    assert notifications.nudge_url(Nudge(title="t", message="m", kind="deadline", source_key="deadline-7-2026-11-02")) == "/?project=7"
    assert notifications.nudge_url(Nudge(title="t", message="m", kind="task_deadline", source_key="task-deadline-3-9-2026-11-02")) == "/?project=3"
    assert notifications.nudge_url(Nudge(title="t", message="m", kind="opportunity")) == "/?section=Opportunities"
    assert notifications.nudge_url(Nudge(title="t", message="m", kind="calendar_event")) == "/?section=Calendar"
    assert notifications.nudge_url(Nudge(title="t", message="m", kind="crew_review")) == "/?section=Inbox"
    assert notifications.nudge_url(Nudge(title="t", message="m", kind="crew_review", crew_member_id=2)) == "/?section=Chat&member=2"


def test_stale_reminders_are_not_pushed_late(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    now = datetime.now(timezone.utc)
    with Session(engine) as session:
        for title, kind, age in (("fresh", "deadline", 1), ("old", "deadline", 30), ("past event", "calendar_event", 3)):
            session.add(Nudge(title=title, message="m", kind=kind, created_at=now - timedelta(hours=age)))
        session.commit()
    sent = []

    async def fake_deliver(nudge_id, **kwargs):
        sent.append(nudge_id)
        return 1

    monkeypatch.setattr(notifications, "engine", engine)
    monkeypatch.setattr(notifications, "deliver_nudge", fake_deliver)
    asyncio.run(notifications.deliver_pending())
    with Session(engine) as session:
        assert [session.get(Nudge, item).title for item in sent] == ["fresh"]


def test_all_day_events_do_not_block_work_blocks(monkeypatch):
    monkeypatch.delenv("ALL_DAY_EVENTS_BLOCK", raising=False)
    session = make_session()
    day = datetime(2026, 11, 3, tzinfo=timezone.utc)
    session.add(CalendarEvent(external_key="holiday", uid="h", title="Public holiday", start_at=day, end_at=day + timedelta(days=1), all_day=True))
    session.commit()
    block = tools.propose_calendar_block(session, title="Edit", start_at=day + timedelta(hours=1), end_at=day + timedelta(hours=2))
    assert block.id is not None
    monkeypatch.setenv("ALL_DAY_EVENTS_BLOCK", "true")
    with pytest.raises(ValueError):
        tools.propose_calendar_block(session, title="Edit", start_at=day + timedelta(hours=3), end_at=day + timedelta(hours=4))


def test_task_section_can_be_edited():
    session = make_session()
    project = tools.create_project(session, Project(title="Album"))
    task = tools.create_project_task(session, project.id, ProjectTask(title="Mix", section="Audio"))
    assert tools.update_project_task(session, task.id, {"section": "Mastering"}).section == "Mastering"


def test_deleting_records_clears_their_links():
    session = make_session()
    project = tools.create_project(session, Project(title="Film"))
    session.add(Opportunity(title="Festival", project_id=project.id))
    member = tools.create_crew_member(session, CrewMember(name="Temp"))
    thread = ChatThread(member_id=member.id)
    session.add(thread)
    session.commit()
    session.add(ChatMessage(thread_id=thread.id, role="user", content="hello"))
    session.commit()
    assert tools.delete_project(session, project.id)
    assert session.exec(select(Opportunity)).one().project_id is None
    assert tools.delete_crew_member(session, member.id)
    assert session.exec(select(ChatThread)).first() is None
    assert session.exec(select(ChatMessage)).first() is None


def test_rejected_claude_request_releases_its_reservation(monkeypatch):
    session = make_session()
    member = CrewMember(name="Eleanor", role="Execution")
    monkeypatch.setattr(deep_reasoning, "enabled", lambda: True)

    async def count(*args):
        return 500

    async def rejected(*args):
        request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
        raise httpx.HTTPStatusError("overloaded", request=request, response=httpx.Response(529, request=request))

    monkeypatch.setattr(ai, "_count_anthropic_input_tokens", count)
    monkeypatch.setattr(ai, "claude_deep_review", rejected)
    answer, provider, _ = asyncio.run(deep_reasoning.maybe_supercharge(
        session, member, "Should I apply for this grant? Is it a good fit?", "Local answer", []))
    row = session.exec(select(ClaudeUsage)).one()
    assert (answer, provider) == ("Local answer", None)
    assert (row.status, row.reserved_usd) == ("failed", 0.0)
    assert deep_reasoning.usage_status(session)["today_calls"] == 0
