"""Phase 4 slice D: the Kitchen's energy gauge and logging without AI."""
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from app import day_context, food_search, health, kitchen
from app.models import Food, MealLog
from tests.test_wardrobe import client, db  # noqa: F401

MEL = ZoneInfo("Australia/Melbourne")
TODAY = date(2026, 12, 7)


def at(hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, 7, hour, minute, tzinfo=MEL).astimezone(timezone.utc)


def test_budget_is_worked_out_overridden_and_grows_with_workouts(db, monkeypatch):
    monkeypatch.setattr(day_context, "zone_for", lambda session: MEL)
    assert kitchen.gauge(db, TODAY)["budget_from"] == "default"
    kitchen.set_profile(db, {"height_cm": 180, "weight_kg": 82, "birth_year": 1988, "body": "male", "activity": "light"})
    # Mifflin-St Jeor: 10*82 + 6.25*180 - 5*38 + 5 = 1760 kcal, x1.375 x4.184 = 10,125 kJ -> 10,130
    budget = kitchen.gauge(db, TODAY)
    assert budget["worked_out_kj"] == 10130 and budget["base_kj"] == 10130 and budget["budget_from"] == "worked_out"
    health.save_days(db, [{"day": TODAY, "kind": "weight_kg", "value": 80}, {"day": TODAY, "kind": "workout_kj", "value": 1500}],
                     now=at(9))
    budget = kitchen.gauge(db, TODAY)
    assert budget["weight_from"] == "health" and budget["worked_out_kj"] < 10130  # Health's weight wins
    assert budget["max_kj"] == budget["base_kj"] + 1500
    kitchen.set_profile(db, {"override_kj": 9000})
    budget = kitchen.gauge(db, TODAY)
    assert budget["base_kj"] == 9000 and budget["max_kj"] == 10500 and budget["budget_from"] == "override"
    for bad in ({"override_kj": 500}, {"height_cm": 6}, {"activity": "couch"}, {"body": "x"}):
        try:
            kitchen.set_profile(db, bad)
            assert False, bad
        except ValueError:
            pass


def test_logging_foods_meals_and_quick_adds(db, monkeypatch):
    monkeypatch.setattr(day_context, "zone_for", lambda session: MEL)
    kitchen.set_profile(db, {"override_kj": 9000})
    oats = {"name": "Rolled oats", "brand": "Uncle Tobys", "code": "9300", "kj_100g": 1560, "protein_100g": 12, "carbs_100g": 58,
            "fat_100g": 8, "serving_g": 40, "serving_label": "1/2 cup"}
    entry = kitchen.log(db, {"food": oats, "servings": 2, "client_id": "a"}, now=at(7, 30))
    assert entry.meal == "breakfast" and entry.grams == 80 and round(entry.kj) == 1248
    again = kitchen.log(db, {"food": oats, "servings": 2, "client_id": "a"}, now=at(7, 31))  # resent from the queue
    assert again.id == entry.id
    kitchen.log(db, {"food": oats, "grams": 40, "client_id": "b"}, now=at(10, 0))  # same barcode: stored once
    assert len(db.exec(__import__("sqlmodel").select(Food)).all()) == 1
    kitchen.log(db, {"name": "Work cake", "kj": 1100, "client_id": "c", "meal": "snack"}, now=at(15, 30))
    screen = kitchen.screen(db, now=at(16))
    assert screen["gauge"]["eaten_kj"] == 1248 + 624 + 1100 and screen["gauge"]["left_kj"] == 9000 - 2972
    assert screen["gauge"]["words"] == "Room for a proper meal"
    assert [m["key"] for m in screen["meals"]] == ["breakfast", "lunch", "dinner", "snack"]
    assert screen["recent"][0]["name"] == "Rolled oats" and screen["recent"][0]["last_grams"] == 40
    meal = kitchen.save_meal_from_log(db, TODAY, "breakfast", "Oats breakfast")
    assert kitchen.recipe_json(meal)["kj_per_serve"] == 1872
    kitchen.log(db, {"recipe_id": meal.id, "client_id": "d"}, now=at(19))
    gone = db.exec(__import__("sqlmodel").select(MealLog).where(MealLog.client_id == "c")).one()
    kitchen.edit_entry(db, gone, {"archived": True})
    assert kitchen.gauge(db, TODAY)["eaten_kj"] == 1248 + 624 + 1872
    try:
        kitchen.log(db, {"name": "Nothing", "kj": 0}, now=at(12))
        assert False
    except ValueError:
        pass


def test_health_food_energy_counts_when_its_more(db, monkeypatch):
    monkeypatch.setattr(day_context, "zone_for", lambda session: MEL)
    kitchen.log(db, {"name": "Toast", "kj": 800}, now=at(8))
    health.save_days(db, [{"day": TODAY, "kind": "dietary_kj", "value": 5200}], now=at(9))  # Lifesum wrote to Health
    budget = kitchen.gauge(db, TODAY)
    assert budget["eaten_kj"] == 5200 and budget["eaten_from"] == "health"


def test_words_stay_kind():
    assert kitchen.words(3000) == "Room for a proper meal"
    assert kitchen.words(500) == "Room for about a snack"
    assert kitchen.words(-100) == "Right about on budget"
    assert "fresh start" in kitchen.words(-2000)


def test_open_food_facts_parsing():
    payload = {"products": [
        {"code": "1", "product_name": "Imported crackers", "brands": "Brand A, Brand B", "countries_tags": ["en:france"],
         "nutriments": {"energy-kcal_100g": 450, "proteins_100g": 9, "carbohydrates_100g": 70, "fat_100g": 15}},
        {"code": "2", "product_name": "Vegemite", "brands": "Bega", "countries_tags": ["en:australia"], "serving_quantity": "5",
         "serving_size": "5 g", "nutriments": {"energy-kj_100g": 789, "proteins_100g": 25.9}},
        {"code": "3", "product_name": "", "nutriments": {"energy-kj_100g": 100}},
        {"code": "4", "product_name": "No energy", "nutriments": {}},
    ]}
    foods = food_search.parse_search(payload)
    assert [food["name"] for food in foods] == ["Vegemite", "Imported crackers"]  # Australian first, junk dropped
    assert foods[0]["serving_g"] == 5 and foods[0]["kj_100g"] == 789
    assert foods[1]["kj_100g"] == round(450 * 4.184, 1) and foods[1]["brand"] == "Brand A"


def test_evening_check_only_when_switched_on(db, monkeypatch):
    monkeypatch.setattr(day_context, "zone_for", lambda session: MEL)
    assert not kitchen.evening_check_due(db, at(20))
    kitchen.set_profile(db, {"evening_check": True})
    assert kitchen.evening_check_due(db, at(20)) and not kitchen.evening_check_due(db, at(18))
    kitchen.log(db, {"name": "Pasta", "kj": 3000, "meal": "dinner"}, now=at(19))
    assert not kitchen.evening_check_due(db, at(20))


def test_api_round_trip(client, monkeypatch):
    async def offline(query, limit=20):
        raise OSError("no network")
    monkeypatch.setattr(food_search, "search", offline)
    data = client.put("/api/v2/kitchen/profile", json={"height_cm": 180, "weight_kg": 82, "birth_year": 1988, "body": "male"}).json()
    assert data["profile"]["set_up"]
    data = client.post("/api/v2/kitchen/log", json={"client_id": "x", "food": {"name": "Banana", "kj_100g": 375, "serving_g": 120,
                                                                                  "source": "own"}, "servings": 1}).json()
    assert data["gauge"]["eaten_kj"] == 450
    found = client.get("/api/v2/kitchen/foods/search", params={"q": "bana"}).json()
    assert found["reached"] is False and found["foods"][0]["name"] == "Banana"
    food_id = found["foods"][0]["id"]
    data = client.patch(f"/api/v2/kitchen/foods/{food_id}", json={"favourite": True}).json()
    assert data["favourites"][0]["id"] == food_id
    assert client.post("/api/v2/kitchen/log", json={"kj": -5}).status_code == 422
    assert client.get("/api/v2/carousel").status_code == 200
