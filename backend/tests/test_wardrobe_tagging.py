"""The Stylist tags clothes from photos (Phase 3, slice B): once, in the background, inside the caps, and only as a
suggestion Marcus accepts."""
import asyncio
import json

import pytest

from app import crew_seats, deep_reasoning, wardrobe, wardrobe_tagging
from app.models import ClaudeUsage, WardrobeItem
from tests.test_wardrobe import JPEG, b64, client, db  # noqa: F401  (shared fixtures)

GOOD = {"name": "navy wool jumper", "layer": "top", "category": "jumper", "colours": ["navy", "teal"],
        "warmth": 4, "formality": 2, "comfort": 5, "rain_ok": False, "seasons": ["autumn", "winter"]}


@pytest.fixture
def live(monkeypatch):
    """Not the preview server, with a Claude key, and no home model that can see photos."""
    monkeypatch.delenv("STARSHIP_PREVIEW", raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("ANTHROPIC_DAILY_CALL_LIMIT", "60")

    async def no_home(_photo):
        return None, ""
    monkeypatch.setattr(wardrobe_tagging, "ask_home", no_home)


def photo_piece(db, **extra):
    return wardrobe.add_item(db, photo=b64(JPEG), client_id=extra.pop("client_id", ""), **extra)


def fake_claude(monkeypatch, answer=GOOD, calls=None):
    async def ask(session, photo, media_type, member_name):
        blocked = wardrobe_tagging._claude_budget(session)
        if blocked:
            return None, "", blocked
        session.add(ClaudeUsage(member_name=member_name, reason=wardrobe_tagging.REASON, status="succeeded"))
        session.commit()
        if calls is not None:
            calls.append(member_name)
        return answer, "claude", None
    monkeypatch.setattr(wardrobe_tagging, "ask_claude", ask)


def run(db, item):
    return asyncio.run(wardrobe_tagging.tag_one(db, item))


def test_a_photo_gets_suggested_tags_from_the_fixed_lists(db, live, monkeypatch):
    wardrobe.seed(db)
    crew_seats.fill(db)
    calls = []
    fake_claude(monkeypatch, calls=calls)
    item = photo_piece(db)
    assert wardrobe_tagging.queue(db) == [item]
    assert run(db, item) == "suggested"
    assert calls == ["Sasha"]
    assert (item.name, item.layer, item.category, item.warmth, item.formality) == ("Navy wool jumper", "top", "jumper", 4, 2)
    assert json.loads(item.colours) == ["navy"]  # "teal" isn't on the list
    assert item.tag_state == "suggested" and item.ai_attempts == 1 and item.ai_source == "claude"
    assert wardrobe_tagging.queue(db) == []
    assert wardrobe.item_json(item)["suggested_by_ai"] is True


def test_what_marcus_filled_in_is_never_overwritten(db, live, monkeypatch):
    fake_claude(monkeypatch)
    item = photo_piece(db, name="Dad's old jumper", layer="top", warmth=5)
    run(db, item)
    assert (item.name, item.warmth, item.category, item.formality) == ("Dad's old jumper", 5, "jumper", 2)


def test_a_kind_from_the_wrong_layer_is_dropped(db, live, monkeypatch):
    fake_claude(monkeypatch, answer={**GOOD, "category": "jeans"})
    item = photo_piece(db)
    run(db, item)
    assert (item.layer, item.category) == ("top", "")


def test_accepting_confirms_and_editing_confirms(db, live, monkeypatch):
    fake_claude(monkeypatch)
    first, second = photo_piece(db), photo_piece(db)
    run(db, first)
    run(db, second)
    wardrobe.edit_item(db, first, {"accept": True})
    assert first.tag_state == "confirmed"
    wardrobe.edit_item(db, second, {"warmth": 3})
    assert second.tag_state == "confirmed" and second.warmth == 3


def test_accepting_an_incomplete_suggestion_leaves_it_to_tag(db, live, monkeypatch):
    fake_claude(monkeypatch, answer={"name": "mystery", "layer": "top"})
    item = photo_piece(db)
    run(db, item)
    assert item.tag_state == "suggested"
    wardrobe.edit_item(db, item, {"accept": True})
    assert item.tag_state == "needs_tags"


def test_crew_chat_keeps_the_last_calls_of_the_day(db, live, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_DAILY_CALL_LIMIT", "12")
    fake_claude(monkeypatch)
    for _ in range(2):
        db.add(ClaudeUsage(member_name="Eleanor", reason="crew chat", status="succeeded"))
    db.commit()
    item = photo_piece(db)
    assert run(db, item) == "skipped"
    assert item.tag_state == "needs_tags" and item.ai_attempts == 0  # waits for a later day, not counted as a try


def test_tagging_has_its_own_daily_share(db, live, monkeypatch):
    monkeypatch.setenv("WARDROBE_TAGGING_DAILY_MAX", "2")
    fake_claude(monkeypatch)
    pieces = [photo_piece(db) for _ in range(3)]
    assert [run(db, piece) for piece in pieces] == ["suggested", "suggested", "skipped"]


def test_no_ai_and_the_preview_server_change_nothing(db, monkeypatch):
    monkeypatch.setenv("STARSHIP_PREVIEW", "true")
    item = photo_piece(db)
    assert asyncio.run(wardrobe_tagging.tag_pending()) == 0
    assert item.tag_state == "needs_tags" and wardrobe.screen(db)["counts"]["tagging"] == 0
    monkeypatch.delenv("STARSHIP_PREVIEW")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    async def no_home(_photo):
        return None, ""
    monkeypatch.setattr(wardrobe_tagging, "ask_home", no_home)
    assert run(db, item) == "skipped" and item.ai_attempts == 0


def test_three_tries_then_it_stops(db, live, monkeypatch):
    fake_claude(monkeypatch, answer=None)
    item = photo_piece(db)
    for _ in range(3):
        assert run(db, item) == "nothing"
    assert item.ai_attempts == 3 and wardrobe_tagging.queue(db) == []


def test_a_piece_tagged_by_hand_while_waiting_is_left_alone(db, live, monkeypatch):
    item = photo_piece(db)

    async def ask(session, photo, media_type, member_name):
        wardrobe.edit_item(session, item, {"layer": "bottom", "category": "jeans", "warmth": 2, "formality": 2})
        return GOOD, "claude", None
    monkeypatch.setattr(wardrobe_tagging, "ask_claude", ask)
    assert run(db, item) == "nothing"
    assert (item.layer, item.tag_state) == ("bottom", "confirmed")


def test_pieces_without_photos_or_removed_are_not_queued(db):
    wardrobe.add_item(db, name="Belt")
    gone = photo_piece(db)
    wardrobe.edit_item(db, gone, {"status": "removed"})
    assert wardrobe_tagging.queue(db) == []


def test_parsing_a_text_answer():
    assert wardrobe_tagging._parse('Here you go: {"layer": "top"} thanks') == {"layer": "top"}
    assert wardrobe_tagging._parse("no json") is None


def test_the_api_accepts_suggested_tags(client, db, live, monkeypatch):
    fake_claude(monkeypatch)
    monkeypatch.setattr(wardrobe_tagging, "engine", db.get_bind())  # the background job opens its own session
    screen = client.post("/api/v2/wardrobe/items", json={"photo": b64(JPEG), "client_id": "abc"}).json()
    # The background job ran after the response (TestClient waits for it).
    item = db.exec(wardrobe_tagging.select(WardrobeItem)).one()
    db.refresh(item)
    assert screen["items"][0]["tag_state"] == "needs_tags"
    assert item.tag_state == "suggested"
    screen = client.get("/api/v2/wardrobe").json()
    assert screen["counts"]["suggested"] == 1
    screen = client.patch(f"/api/v2/wardrobe/items/{item.id}", json={"accept": True}).json()
    assert screen["items"][0]["tag_state"] == "confirmed" and screen["counts"]["suggested"] == 0


def test_the_claude_call_sends_the_photo_and_records_its_cost(db, live, monkeypatch):
    import httpx
    sent = {}

    def handler(request):
        sent.update(json.loads(request.content))
        return httpx.Response(200, json={"content": [{"type": "tool_use", "name": "tag_piece", "input": GOOD}],
                                         "usage": {"input_tokens": 1800, "output_tokens": 120}})
    real = httpx.AsyncClient
    monkeypatch.setattr(wardrobe_tagging.httpx, "AsyncClient",
                        lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    answer, source, skipped = asyncio.run(wardrobe_tagging.ask_claude(db, JPEG, "image/jpeg", "Sasha"))
    assert (answer, source, skipped) == (GOOD, "claude", None)
    image = sent["messages"][0]["content"][0]
    assert image["type"] == "image" and image["source"]["media_type"] == "image/jpeg"
    assert sent["tools"][0]["name"] == "tag_piece" and sent["model"] == deep_reasoning.MODEL_DEFAULT
    usage = db.exec(wardrobe_tagging.select(ClaudeUsage)).one()
    assert (usage.reason, usage.status, usage.reserved_usd) == ("wardrobe tagging", "succeeded", 0.0)
    assert usage.cost_usd == pytest.approx((1800 * 2 + 120 * 10) / 1_000_000)


def test_a_refused_claude_call_frees_its_reservation(db, live, monkeypatch):
    import httpx
    real = httpx.AsyncClient
    monkeypatch.setattr(wardrobe_tagging.httpx, "AsyncClient",
                        lambda **kw: real(transport=httpx.MockTransport(lambda r: httpx.Response(400)), **kw))
    assert asyncio.run(wardrobe_tagging.ask_claude(db, JPEG, "image/jpeg", "Sasha")) == (None, "", None)
    usage = db.exec(wardrobe_tagging.select(ClaudeUsage)).one()
    assert (usage.status, usage.reserved_usd) == ("failed", 0.0)
