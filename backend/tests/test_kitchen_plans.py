"""Phase 4 slice E: meal photos the Cook reads, the dinner plan and the grocery list."""
import asyncio
import base64
import json
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app import day_context, kitchen, kitchen_photo, wardrobe
from app.models import GroceryItem, MealLog, Recipe
from tests.test_wardrobe import client, db  # noqa: F401

MEL = ZoneInfo("Australia/Melbourne")
TODAY = date(2026, 12, 7)
JPEG = base64.b64encode(b"\xff\xd8\xff" + b"0" * 64).decode()
GUESS = {"name": "chicken stir-fry with rice", "items": [{"name": "Rice", "grams": 200}, {"name": "Chicken", "grams": 150}],
         "grams": 450, "kj": 2800, "protein_g": 42, "carbs_g": 70, "fat_g": 18}


def at(hour: int, day: date = TODAY) -> datetime:
    return datetime(day.year, day.month, day.day, hour, tzinfo=MEL).astimezone(timezone.utc)


def _setup(db, monkeypatch, tmp_path):
    monkeypatch.setattr(day_context, "zone_for", lambda session: MEL)
    monkeypatch.setenv("STARSHIP_MEDIA_DIR", str(tmp_path))
    monkeypatch.setattr(kitchen, "_today", lambda session, now=None: TODAY)


def test_a_photo_counts_only_once_accepted(db, monkeypatch, tmp_path):
    _setup(db, monkeypatch, tmp_path)
    monkeypatch.setattr(kitchen_photo, "enabled", lambda: True)
    row = kitchen.add_photo(db, {"photo": JPEG, "client_id": "p1"}, now=at(19))
    assert row.status == "suggested" and row.meal == "dinner" and row.ai_state == "reading"
    assert kitchen.add_photo(db, {"photo": JPEG, "client_id": "p1"}, now=at(19)).id == row.id  # resent from the queue
    assert (tmp_path / "kitchen" / row.photo).is_file()

    async def home(photo):
        return GUESS, "ollama:test"
    monkeypatch.setattr(kitchen_photo, "ask_home", home)
    assert asyncio.run(kitchen_photo.read_one(db, row)) == "ready"
    db.refresh(row)
    assert row.name == "Chicken stir-fry with rice" and row.kj == 2800 and row.ai_source == "ollama:test"
    screen = kitchen.screen(db, now=at(19))
    assert screen["gauge"]["eaten_kj"] == 0  # a guess doesn't count
    suggestion = screen["suggestions"][0]
    assert suggestion["ai_state"] == "ready" and suggestion["photo"].startswith("api/v2/kitchen/photos/")
    assert [item["name"] for item in suggestion["items"]] == ["Rice", "Chicken"]
    kitchen.accept(db, row, portion=1.5)
    assert row.status == "logged" and row.kj == 4200 and row.protein_g == 63 and row.grams == 675
    kitchen.accept(db, row, portion=1.5)  # a resend changes nothing
    assert row.kj == 4200
    screen = kitchen.screen(db, now=at(19))
    assert screen["gauge"]["eaten_kj"] == 4200 and screen["suggestions"] == []


def test_caps_make_a_photo_wait_and_bad_guesses_are_refused(db, monkeypatch, tmp_path):
    _setup(db, monkeypatch, tmp_path)
    monkeypatch.setattr(kitchen_photo, "enabled", lambda: True)
    row = kitchen.add_photo(db, {"photo": JPEG}, now=at(12))

    async def no_home(photo):
        return None, ""

    async def capped(session, photo, media_type, member_name):
        return None, "", "today's Claude calls are kept for crew chat"
    monkeypatch.setattr(kitchen_photo, "ask_home", no_home)
    monkeypatch.setattr(kitchen_photo, "ask_claude", capped)
    assert asyncio.run(kitchen_photo.read_one(db, row)) == "waiting"
    assert row.ai_state == "waiting" and row.ai_attempts == 0
    try:
        kitchen.accept(db, row)
        assert False
    except ValueError:
        pass
    assert not kitchen_photo.apply_guess(db, row, {**GUESS, "kj": 99999}, "claude")  # a misread
    assert not kitchen_photo.apply_guess(db, row, {"name": "Toast"}, "claude")
    # He logs it by hand instead: the suggestion is hidden, nothing counts twice.
    kitchen.edit_entry(db, row, {"archived": True})
    assert kitchen.screen(db, now=at(12))["suggestions"] == []
    try:
        kitchen.add_photo(db, {"photo": base64.b64encode(b"GIF89a").decode()})
        assert False
    except ValueError:
        pass


def test_dinner_plan_builds_the_grocery_list(db, monkeypatch, tmp_path):
    _setup(db, monkeypatch, tmp_path)
    curry = Recipe(name="Curry", serves=2, items=json.dumps([{"name": "Rice", "grams": 300, "kj": 1500},
                                                            {"name": "Chicken thigh", "grams": 500, "kj": 3000}]))
    pasta = Recipe(name="Pasta", serves=1, items=json.dumps([{"name": "rice", "grams": 0}, {"name": "Pasta", "grams": 120}]))
    db.add(curry)
    db.add(pasta)
    db.commit()
    kitchen.set_plan(db, TODAY, curry.id, serves=2)
    kitchen.set_plan(db, TODAY + timedelta(days=2), curry.id, serves=1)
    kitchen.set_plan(db, TODAY + timedelta(days=3), pasta.id)
    kitchen.add_grocery(db, "Milk", "2 L", client_id="g1")
    kitchen.add_grocery(db, "Milk", "2 L", client_id="g1")  # resent
    lists = {row["name"]: row for row in kitchen.groceries_json(db)}
    assert lists["Rice"]["amount"] == "450 g" and lists["Chicken thigh"]["amount"] == "750 g"
    assert lists["Pasta"]["amount"] == "120 g" and lists["Milk"]["amount"] == "2 L" and not lists["Milk"]["from_plan"]
    assert len(lists) == 4
    rice = db.exec(__import__("sqlmodel").select(GroceryItem).where(GroceryItem.key == "rice")).one()
    kitchen.change_grocery(db, rice, {"ticked": True})
    kitchen.set_plan(db, TODAY + timedelta(days=2), None)  # clear a day: amounts shrink, the tick stays
    lists = {row["name"]: row for row in kitchen.groceries_json(db)}
    assert lists["Rice"]["amount"] == "300 g" and lists["Rice"]["ticked"] and lists["Chicken thigh"]["amount"] == "500 g"
    kitchen.set_plan(db, TODAY + timedelta(days=3), curry.id)  # swap pasta for curry: pasta goes
    assert "Pasta" not in {row["name"] for row in kitchen.groceries_json(db)}
    plan = kitchen.plan_json(db, TODAY)
    assert plan[0]["label"] == "Today" and plan[0]["dinner"]["name"] == "Curry" and plan[2]["dinner"] is None
    assert kitchen.clear_ticked(db) == 1
    assert "Rice" not in {row["name"] for row in kitchen.groceries_json(db)}
    try:
        kitchen.set_plan(db, TODAY + timedelta(days=60), curry.id)
        assert False
    except ValueError:
        pass


def test_api_round_trip(client, db, monkeypatch, tmp_path):
    monkeypatch.setenv("STARSHIP_MEDIA_DIR", str(tmp_path))
    monkeypatch.setattr(kitchen_photo, "enabled", lambda: False)  # no model here
    data = client.post("/api/v2/kitchen/photo", json={"photo": JPEG, "client_id": "x", "meal": "lunch"}).json()
    suggestion = data["suggestions"][0]
    assert suggestion["ai_state"] == "waiting"
    assert client.get("/" + suggestion["photo"]).status_code == 200
    assert client.patch(f"/api/v2/kitchen/log/{suggestion['id']}", json={"accept": True}).status_code == 422
    kitchen_photo.apply_guess(db, db.get(MealLog, suggestion["id"]), GUESS, "claude")
    data = client.patch(f"/api/v2/kitchen/log/{suggestion['id']}", json={"accept": True, "kj": 2000, "name": "Stir-fry"}).json()
    assert data["gauge"]["eaten_kj"] == 2000 and data["meals"][1]["items"][0]["name"] == "Stir-fry"
    assert data["meals"][1]["items"][0]["protein_g"] == 30  # macros follow his number
    assert len(data["plan"]) == 7
    data = client.post("/api/v2/kitchen/groceries", json={"name": "Eggs", "amount": "a dozen"}).json()
    line = data["groceries"][0]
    data = client.patch(f"/api/v2/kitchen/groceries/{line['id']}", json={"ticked": True}).json()
    assert data["groceries"][0]["ticked"]
    assert client.post("/api/v2/kitchen/groceries/clear-ticked").json()["groceries"] == []
    assert client.put(f"/api/v2/kitchen/plan/{date.today().isoformat()}", json={"recipe_id": 999}).status_code == 404
