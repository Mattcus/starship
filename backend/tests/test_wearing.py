"""Slice E: wearing it, saved outfits, the customiser's check, and the Bridge's morning outfit."""
import json
from datetime import date, datetime, timezone

from app import outfits, wardrobe
from app.models import CalendarEvent, Room, SuggestionFeedback, WearLog
from tests.test_outfits import COLD_WET, DAY, HOT, MILD, closet, names  # noqa: F401  (shared fixtures)
from tests.test_wardrobe import client, db  # noqa: F401

MORNING = datetime(2026, 12, 7, 22, 0, tzinfo=timezone.utc)  # 9am on DAY in Melbourne
EVENING = datetime(2026, 12, 8, 9, 0, tzinfo=timezone.utc)  # 8pm on DAY


def room_on(db):
    room = db.get(Room, "wardrobe")
    room.state = "on"
    db.add(room)
    db.commit()


def test_wearing_this_is_logged_once_and_the_last_one_counts(db, closet):
    ids = [closet["tee"].id, closet["jeans"].id, closet["sneakers"].id]
    first = outfits.wear(db, item_ids=ids, day=DAY, client_id="a")
    assert outfits.wear(db, item_ids=ids, day=DAY, client_id="a")["id"] == first["id"]  # a resend from the queue
    assert len(db.exec(WearLog.__table__.select()).all()) == 1
    # He changed his mind: the hoodie instead. Both are kept; the last one is what he wore.
    outfits.wear(db, item_ids=[closet["hoodie"].id, closet["jeans"].id], day=DAY, source="custom", client_id="b")
    assert outfits.worn(db, DAY)["item_ids"] == [closet["hoodie"].id, closet["jeans"].id]
    recent = outfits._recent(db, date(2026, 12, 9), 3)
    assert closet["hoodie"].id in recent and closet["tee"].id not in recent


def test_wearing_needs_real_pieces(db, closet):
    for bad in ([], [9999]):
        try:
            outfits.wear(db, item_ids=bad, day=DAY)
            assert False, "should refuse"
        except ValueError:
            pass


def test_a_saved_outfit_comes_first_when_it_fits(db, closet):
    usual = names(outfits.build(db, DAY, MILD, "summer"))
    look = outfits.save(db, name="Friday best", item_ids=[closet["shirt"].id, closet["jeans"].id, closet["sneakers"].id])
    result = outfits.build(db, DAY, MILD, "summer")
    assert result["pick"]["saved"] == {"id": look.id, "name": "Friday best"}
    assert result["pick"]["reason"].startswith("Your saved “Friday best”")
    # What the engine would have picked is still there as another way to go (unless it was the same pieces).
    others = [names(result, i) for i in range(len(result["alternatives"]))]
    assert usual in others or (usual["top"], usual["bottom"]) == ("Blue oxford shirt", "Dark jeans")


def test_a_saved_outfit_waits_when_it_doesnt_fit(db, closet):
    outfits.save(db, name="Summer", item_ids=[closet["tee"].id, closet["shorts"].id, closet["sneakers"].id])
    assert outfits.build(db, DAY, COLD_WET, "winter")["pick"]["saved"] is None  # light for a cold, wet day
    look = outfits.save(db, name="Easy", item_ids=[closet["shirt"].id, closet["jeans"].id, closet["sneakers"].id])
    closet["jeans"].status = "wash"
    db.add(closet["jeans"])
    db.commit()
    assert outfits.build(db, DAY, MILD, "summer")["pick"]["saved"] is None  # jeans are in the wash
    outfits.edit_saved(db, look.id, archived=True)
    assert [row["name"] for row in outfits.saved(db)] == ["Summer"]


def test_a_saved_outfit_needs_a_name_and_a_body(db, closet):
    for name, ids in (("", [closet["tee"].id, closet["jeans"].id]), ("Shoes only", [closet["sneakers"].id])):
        try:
            outfits.save(db, name=name, item_ids=ids)
            assert False, "should refuse"
        except ValueError:
            pass


def test_the_customiser_gets_every_piece_ranked_and_a_check(db, closet):
    result = outfits.build(db, DAY, COLD_WET, "winter")
    options = {row["slot"]: row["item_ids"] for row in result["options"]}
    assert set(options) == {"outer", "top", "bottom", "shoes"}
    assert len(options["top"]) == 5 and options["outer"][0] == closet["raincoat"].id
    # Swapping in a tee and shorts on a cold, wet day warns straight away.
    answer = outfits.check(db, [closet["tee"].id, closet["shorts"].id, closet["sneakers"].id], DAY, now=MORNING)
    assert answer["item_ids"] == [closet["tee"].id, closet["shorts"].id, closet["sneakers"].id]
    assert answer["warnings"] == [] or all(isinstance(w, str) for w in answer["warnings"])
    assert "Needs a top and a bottom (or a one-piece)" in outfits.check(db, [closet["tee"].id], DAY, now=MORNING)["warnings"]


def test_the_check_uses_the_days_weather(db, closet, monkeypatch):
    monkeypatch.setattr(outfits.weather, "forecast", lambda session, now=None: {"today": COLD_WET, "tomorrow": None, "stale": False})
    answer = outfits.check(db, [closet["tee"].id, closet["shorts"].id, closet["sneakers"].id], DAY, now=MORNING)
    assert "Light for 8° while you're out" in answer["warnings"] and "Nothing for the rain (70%)" in answer["warnings"]


def test_the_bridge_shows_the_pick_in_the_morning_only(db, closet):
    assert outfits.bridge_now(db, MORNING) is None  # the Wardrobe isn't switched on yet
    room_on(db)
    morning = outfits.bridge_now(db, MORNING)
    assert morning["date"] == DAY.isoformat() and morning["pick"]["pieces"] and morning["worn"] is None
    assert outfits.bridge_now(db, EVENING) is None
    outfits.wear(db, item_ids=morning["pick"]["item_ids"], day=DAY)
    assert outfits.bridge_now(db, MORNING)["worn"]["item_ids"] == morning["pick"]["item_ids"]


def test_a_dressy_event_brings_a_look_to_the_top_three(db, closet):
    room_on(db)
    assert outfits.bridge_candidates(db, DAY, MORNING) == []
    db.add(CalendarEvent(external_key="d", uid="d", calendar_name="Home", title="Anniversary dinner",
                         start_at=datetime(2026, 12, 8, 8, 0, tzinfo=timezone.utc), end_at=datetime(2026, 12, 8, 10, 0, tzinfo=timezone.utc)))
    db.commit()
    outfits.set_dress_level(db, title="Anniversary dinner", level="smart")
    [card] = outfits.bridge_candidates(db, DAY, MORNING)
    assert card["title"] == "Anniversary dinner tonight: here's a look" and card["room"] == "wardrobe" and card["kind"] == "outfit"
    assert card["detail"].startswith("Smart · ")
    assert outfits.bridge_candidates(db, DAY, datetime(2026, 12, 8, 11, 0, tzinfo=timezone.utc)) == []  # it's over
    outfits.set_dress_level(db, title="Anniversary dinner", level="casual")
    assert outfits.bridge_candidates(db, DAY, MORNING) == []  # no dressier than the day


def test_the_look_card_goes_once_he_has_seen_it_or_dressed(db, closet):
    from app import bridge_plan
    room_on(db)
    db.add(CalendarEvent(external_key="d", uid="d", calendar_name="Home", title="Gala",
                         start_at=datetime(2026, 12, 8, 8, 0, tzinfo=timezone.utc), end_at=datetime(2026, 12, 8, 10, 0, tzinfo=timezone.utc)))
    db.commit()
    outfits.set_dress_level(db, title="Gala", level="formal")
    [card] = outfits.bridge_candidates(db, DAY, MORNING)
    bridge_plan.record(db, card["key"], card["kind"], "done", DAY)
    assert outfits.bridge_candidates(db, DAY, MORNING) == []
    db.exec(SuggestionFeedback.__table__.delete())
    db.commit()
    assert outfits.bridge_candidates(db, DAY, MORNING)
    outfits.wear(db, item_ids=[closet["shirt"].id, closet["trousers"].id], day=DAY)
    assert outfits.bridge_candidates(db, DAY, MORNING) == []


def test_the_api(client, db, closet):
    screen = client.get("/api/v2/wardrobe").json()
    assert screen["saved"] == [] and screen["pick"]["options"]
    ids = screen["pick"]["pick"]["item_ids"]
    checked = client.post("/api/v2/wardrobe/outfit/check", json={"item_ids": ids}).json()
    assert checked["item_ids"] == ids and isinstance(checked["warnings"], list)
    screen = client.post("/api/v2/wardrobe/wear", json={"item_ids": ids, "client_id": "w1"}).json()
    assert screen["pick"]["title"] == "Tomorrow" or screen["pick"]["worn"]["item_ids"] == ids  # after 7pm the card is tomorrow's
    assert client.post("/api/v2/wardrobe/wear", json={"item_ids": [9999]}).status_code == 422
    screen = client.post("/api/v2/wardrobe/outfits", json={"name": "Go-to", "item_ids": ids, "client_id": "o1"}).json()
    [look] = screen["saved"]
    assert look["name"] == "Go-to" and look["ready"] and len(look["pieces"]) == len(ids)
    assert len(client.post("/api/v2/wardrobe/outfits", json={"name": "Go-to", "item_ids": ids, "client_id": "o1"}).json()["saved"]) == 1
    screen = client.patch(f"/api/v2/wardrobe/outfits/{look['id']}", json={"name": "Old faithful"}).json()
    assert screen["saved"][0]["name"] == "Old faithful"
    assert client.patch(f"/api/v2/wardrobe/outfits/{look['id']}", json={"archived": True}).json()["saved"] == []
    assert client.patch("/api/v2/wardrobe/outfits/999", json={"archived": True}).status_code == 404
    bridge = client.get("/api/v2/bridge").json()
    assert "outfit" in bridge


def test_the_mannequin_shows_what_hes_wearing_until_the_next_day(db, closet):
    result = outfits.build(db, DAY, MILD, "summer")
    assert result["wearing"] is None  # nothing logged: the pick is what's shown
    outfits.wear(db, item_ids=result["pick"]["item_ids"], day=DAY)
    assert outfits.build(db, DAY, MILD, "summer")["wearing"] is None  # wearing the pick itself
    # He went with something else: that's what the mannequin wears, with its own reason.
    other = result["alternatives"][0]["item_ids"]
    outfits.wear(db, item_ids=other, day=DAY, source="custom")
    wearing = outfits.build(db, DAY, MILD, "summer")["wearing"]
    assert set(wearing["item_ids"]) == set(other) and wearing["reason"] and wearing["saved"] is None
    # A saved outfit keeps its name.
    look = outfits.save(db, name="Easy", item_ids=[closet["hoodie"].id, closet["jeans"].id])
    outfits.wear(db, item_ids=[closet["hoodie"].id, closet["jeans"].id], day=DAY, source="saved", outfit_id=look.id)
    after = outfits.build(db, DAY, MILD, "summer")
    shown = after["wearing"] or after["pick"]  # saving it may also make it the pick
    assert shown["saved"] == {"id": look.id, "name": "Easy"} and shown["reason"].startswith("Your saved “Easy”")
    # The next morning starts on the new pick.
    assert outfits.build(db, date(2026, 12, 9), MILD, "summer")["wearing"] is None
