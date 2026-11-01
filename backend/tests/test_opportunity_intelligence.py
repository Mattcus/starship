import asyncio
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlmodel import SQLModel, Session, create_engine, select

from app import opportunity_intelligence as intelligence
from app.models import CalendarEvent, Opportunity, OpportunitySource


def make_session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    return Session(engine)


def test_weighted_fit_and_urgency_are_separate():
    strong = {"financial": 5, "flexibility": 5, "skills": 5, "strategic": 5, "feasibility": 5, "efficiency": 5}
    fit, normal_priority = intelligence.score_opportunity(strong, today=date(2026, 10, 20))
    urgent_fit, urgent_priority = intelligence.score_opportunity(strong, deadline=date(2026, 10, 22), today=date(2026, 10, 20))
    assert fit == urgent_fit == 100
    assert normal_priority == 75
    assert urgent_priority == 100
    assert intelligence.immediate_alert_priority(urgent_priority)
    assert not intelligence.immediate_alert_priority(normal_priority)


def test_low_suitability_is_not_promoted_only_by_deadline():
    dimensions = {"financial": 1, "flexibility": 1, "skills": 1, "strategic": 1, "feasibility": 1, "efficiency": 1}
    fit, priority = intelligence.score_opportunity(dimensions, deadline=date(2026, 10, 21), today=date(2026, 10, 20))
    assert fit == 20
    assert priority < 85
    assert not intelligence.immediate_alert_priority(priority)


def test_profile_weights_are_normalized_and_can_change_score():
    dimensions = {"financial": 5, "flexibility": 0, "skills": 0, "strategic": 0, "feasibility": 0, "efficiency": 0}
    default_score, _ = intelligence.score_opportunity(dimensions)
    configured = intelligence.normalized_weights({"financial": 1, "flexibility": 1, "skills": 1, "strategic": 1, "feasibility": 1, "efficiency": 1})
    even_score, _ = intelligence.score_opportunity(dimensions, weights=configured)
    assert sum(configured.values()) == 100
    assert default_score == 25
    assert even_score == 15


def test_canonical_url_drops_tracking_and_fragment():
    url = intelligence.canonicalize_url("https://Example.com/jobs/42?utm_source=newsletter&role=artist#apply")
    assert url == "https://example.com/jobs/42?role=artist"


def test_rss_and_atom_candidates_are_extracted():
    xml = """<?xml version='1.0'?><feed xmlns='http://www.w3.org/2005/Atom'><entry><title>Motion artist callout</title><link href='/calls/7'/><summary>Paid creative opportunity</summary><updated>2026-10-20</updated></entry></feed>"""
    found = intelligence._rss_candidates(xml, "https://example.org/feed.xml")
    assert found[0]["title"] == "Motion artist callout"
    assert found[0]["url"] == "https://example.org/calls/7"


def test_near_duplicate_titles_across_sources_are_merged():
    with make_session() as session:
        existing = Opportunity(title="Senior Motion Designer Contract", canonical_url="https://one.example/jobs/1", source_url="https://one.example/jobs/1")
        session.add(existing)
        session.commit()
        matched = intelligence._similar_existing(session, "Senior Motion Designer Contract", "https://two.example/job")
        assert matched is not None
        assert matched.id == existing.id


def test_source_failure_is_persisted_and_does_not_create_records(monkeypatch):
    async def fail(_url, **_kwargs):
        raise RuntimeError("simulated upstream timeout")

    monkeypatch.setattr(intelligence, "_get_public", fail)
    with make_session() as session:
        source = OpportunitySource(name="Test source", canonical_url="https://example.org/jobs", enabled=True)
        session.add(source)
        session.commit()
        session.refresh(source)
        result = asyncio.run(intelligence._collect_source(session, source, force=True))
        stored = session.get(OpportunitySource, source.id)
        assert result["state"] == "error"
        assert stored.verification_state == "error"
        assert stored.consecutive_errors == 1
        assert "simulated upstream timeout" in stored.last_error
        assert session.exec(select(Opportunity)).all() == []


def test_rss_source_creates_scored_evidence_linked_record_and_updates_it(monkeypatch):
    live_deadline = date.today() + timedelta(days=2)

    async def fake_get(url, **_kwargs):
        if url == "https://example.org/feed.xml":
            return ("""<rss><channel><item><title>Paid motion design contract</title><link>https://example.org/jobs/one</link><description>Remote Australian contract, budget stated.</description></item></channel></rss>""", "application/rss+xml", url)
        return (f"<html><body><h1>Paid motion design contract</h1><p>Remote in Australia. Apply by {live_deadline.isoformat()}. Fee $8,000.</p></body></html>", "text/html", url)

    async def fake_analyze(_session, _source, _candidate, _text, _profile):
        return {
            "is_opportunity": True, "title": "Paid motion design contract", "opportunity_type": "freelance",
            "summary": "A remote contract for motion design.", "category": "work", "organisation": "Example Studio",
            "geographic_scope": "Australia", "remote_eligibility": "confirmed", "compensation": "$8,000",
            "deadline": live_deadline.isoformat(), "event_date": None, "eligibility_status": "confirmed",
            "estimated_effort_hours": 40, "estimated_expenses": "$0", "rationale": "Good rate and remote.",
            "recommended_next_action": "Review the brief.", "evidence": "The page states remote in Australia and $8,000.",
            "confidence": 90, "dimensions": {"financial": 5, "flexibility": 5, "skills": 5, "strategic": 3, "feasibility": 5, "efficiency": 4},
        }

    monkeypatch.setattr(intelligence, "_get_public", fake_get)
    monkeypatch.setattr(intelligence, "_analyze", fake_analyze)
    with make_session() as session:
        source = OpportunitySource(name="Test feed", canonical_url="https://example.org/feed.xml",
                                  feed_url="https://example.org/feed.xml", collection_method="rss")
        session.add(source)
        session.commit()
        session.refresh(source)
        report = asyncio.run(intelligence.collect_due(session, force_source_id=source.id))
        assert report["new"] == 1
        item = session.exec(select(Opportunity)).one()
        assert item.source_id == source.id
        assert item.opportunity_fit_score is not None
        assert item.opportunity_fit_score > 70
        assert item.action_priority_score >= 85
        assert item.supporting_evidence.startswith("The page states")
        assert item.last_verified_at is not None
        item.pipeline_stage = "interested"
        session.add(item)
        session.commit()
        updated = asyncio.run(intelligence.collect_due(session, force_source_id=source.id))
        assert updated["new"] == 0
        saved = session.exec(select(Opportunity)).one()
        assert saved.pipeline_stage == "interested"
        assert saved.opportunity_fit_score == item.opportunity_fit_score


def test_local_private_and_non_http_source_urls_are_rejected():
    for value in ("file:///tmp/feed.xml", "https://user:pass@example.org/"):
        with pytest.raises(ValueError):
            intelligence.canonicalize_url(value)
    with pytest.raises(ValueError):
        asyncio.run(intelligence._resolve_public("http://127.0.0.1/admin"))


def test_seed_repairs_the_old_creative_victoria_sitemap_in_place(monkeypatch, tmp_path):
    import json
    catalog = [{
        "name": "Creative Victoria — Funding Opportunities",
        "canonical_url": "https://creative.vic.gov.au/funding-opportunities/find-a-funding-opportunity",
        "category": "funding", "subcategory": "Victorian creative grants", "geographic_scope": "Victoria",
        "opportunity_types": ["grant"], "priority": 5, "collection_method": "page",
        "polling_interval_hours": 24, "keywords": ["grant"], "project_tags": ["Flammington Studios"],
        "matching_rules": "Check current rounds.",
    }]
    path = tmp_path / "sources.json"
    path.write_text(json.dumps(catalog), encoding="utf-8")
    monkeypatch.setattr(intelligence, "CATALOG", str(path))
    with make_session() as session:
        old = OpportunitySource(name="Creative Victoria — Funding Sitemap", canonical_url="https://creative.vic.gov.au/sitemap",
                                verification_state="error", last_error="old bad route", consecutive_errors=3)
        session.add(old)
        session.commit()
        source_id = old.id
        assert intelligence.seed_sources(session) == 1
        repaired = session.get(OpportunitySource, source_id)
        assert repaired.canonical_url == catalog[0]["canonical_url"]
        assert repaired.name == catalog[0]["name"]
        assert repaired.verification_state == "catalogued"
        assert repaired.consecutive_errors == 0
        assert repaired.last_error == ""


def test_scheduled_and_manual_source_scans_are_serialized(monkeypatch, tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'scan-lock.db'}", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        source = OpportunitySource(name="Test source", canonical_url="https://example.org/jobs")
        session.add(source)
        session.commit()
        source_id = source.id

    active = 0
    maximum_active = 0

    async def fake_collect(_session, _source, **_kwargs):
        nonlocal active, maximum_active
        active += 1
        maximum_active = max(maximum_active, active)
        await asyncio.sleep(0.01)
        active -= 1
        return {"source_id": _source.id, "state": "verified", "new": 0}

    monkeypatch.setattr(intelligence, "_collect_source", fake_collect)

    async def run_two_scans():
        with Session(engine) as first, Session(engine) as second:
            await asyncio.gather(
                intelligence.collect_due(first, force_source_id=source_id),
                intelligence.collect_due(second, force_source_id=source_id),
            )

    asyncio.run(run_two_scans())
    assert maximum_active == 1



def test_embed_links_are_not_treated_as_feeds_and_repairs_apply():
    html = ('<link rel="alternate" type="text/xml+oembed" href="https://example.org/wp-json/oembed/1.0/embed?format=xml">'
            '<link rel="alternate" type="application/rss+xml" href="https://example.org/feed/">')
    parser = intelligence._PageParser()
    parser.feed(html)
    assert parser.feeds == ["https://example.org/feed/"]
    session = make_session()
    session.add(OpportunitySource(name="VicScreen", canonical_url="https://vicscreen.vic.gov.au/funding/",
                                  feed_url="https://vicscreen.vic.gov.au/wp-json/oembed/1.0/embed?format=xml"))
    session.add(OpportunitySource(name="Epic", canonical_url="https://www.unrealengine.com/megagrants",
                                  last_error="Could not confirm robots policy (HTTP 403)."))
    session.commit()
    intelligence.repair_sources(session)
    rows = {row.name: row for row in session.exec(select(OpportunitySource)).all()}
    assert rows["VicScreen"].feed_url == "" and rows["VicScreen"].enabled
    assert not rows["Epic"].enabled and "blocks automated checks" in rows["Epic"].last_error
