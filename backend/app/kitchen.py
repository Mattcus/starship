"""The Kitchen (Phase 4, slice D): the daily energy gauge and food logging. Plain rules, no AI.

- The base budget is worked out from height, weight, age, body and an ordinary day's activity (Mifflin-St Jeor), or
  Marcus types his own. The gauge's max is the base plus what he burnt in workouts (from Apple Health).
- What he eats fills it: his own log, or Apple Health's food energy (so Lifesum keeps working), whichever is more.
- Light touch: no red and no guilt, just how much room is left in plain words.
- Food comes from his own foods, recent and favourite ones, saved meals, Open Food Facts search, or a quick add.
- Slice E: a meal photo becomes a "suggested" entry the Cook reads in the background (kitchen_photo.py); it counts only
  once accepted. Dinners are planned from saved meals and the grocery list is built from them by plain rules.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone

from sqlmodel import Session, select

from . import day_context, health
from .models import EnergyProfile, Food, GroceryItem, MealLog, MealPlan, Recipe, Room

ROOM = "kitchen"
MEALS = (("breakfast", "Breakfast"), ("lunch", "Lunch"), ("dinner", "Dinner"), ("snack", "Snacks"))
MEAL_KEYS = {key for key, _ in MEALS}
# An ordinary day without workouts (workouts are added on top from Apple Health).
ACTIVITY = {"sitting": ("Mostly sitting", 1.2), "light": ("Some walking", 1.375),
            "on_feet": ("On my feet a lot", 1.55), "physical": ("Physical work", 1.725)}
BODIES = {"male": "Male", "female": "Female"}
KCAL_TO_KJ = 4.184
KJ_PER_G = {"protein": 17, "carbs": 17, "fat": 37}
PROTEIN_G_PER_KG = 1.6
FAT_SHARE = 0.30
DEFAULT_BUDGET_KJ = 8700  # Australia's reference adult, used only until the budget is set up
RECENT = 12


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _today(session: Session, now: datetime | None = None) -> date:
    return (now or _now()).astimezone(day_context.zone_for(session)).date()


def seed(session: Session) -> bool:
    """Open the Kitchen the first time, like the Wardrobe and Observatory (D17). A room Marcus switched off stays off."""
    room = session.get(Room, ROOM)
    if room is None or room.setup_status != "not_started" or json.loads(room.modules or "[]") != ["setup"]:
        return False
    room.modules, room.setup_status, room.updated_at = json.dumps(["kitchen"]), "done", _now()
    if room.state == "dimmed":
        room.state = "on"
    session.add(room)
    session.commit()
    return True


# ---------------------------------------------------------------- the budget

def profile(session: Session) -> EnergyProfile:
    row = session.get(EnergyProfile, 1)
    if row is None:
        row = EnergyProfile(id=1)
        session.add(row)
        session.commit()
        session.refresh(row)
    return row


def set_profile(session: Session, changes: dict) -> EnergyProfile:
    row = profile(session)
    for key in ("height_cm", "weight_kg", "birth_year", "override_kj"):
        if key in changes:
            setattr(row, key, changes[key] or None)
    if "body" in changes:
        if changes["body"] not in BODIES and changes["body"] != "":
            raise ValueError("Pick male or female for the formula.")
        row.body = changes["body"]
    if "activity" in changes:
        if changes["activity"] not in ACTIVITY:
            raise ValueError("Pick how active an ordinary day is.")
        row.activity = changes["activity"]
    if "evening_check" in changes:
        row.evening_check = bool(changes["evening_check"])
    if row.height_cm is not None and not 100 <= row.height_cm <= 250:
        raise ValueError("Height should be in centimetres.")
    if row.weight_kg is not None and not 30 <= row.weight_kg <= 300:
        raise ValueError("Weight should be in kilograms.")
    if row.birth_year is not None and not 1920 <= row.birth_year <= date.today().year - 14:
        raise ValueError("That birth year doesn't look right.")
    if row.override_kj is not None and not 3000 <= row.override_kj <= 25000:
        raise ValueError("A daily budget is usually between 3,000 and 25,000 kJ.")
    row.updated_at = _now()
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def weight(session: Session, today: date) -> tuple[float | None, str]:
    """His latest weight: Apple Health first, then the number he typed."""
    reading = health.latest(session, "weight_kg", today)
    if reading:
        return reading.value, "health"
    row = profile(session)
    return row.weight_kg, "typed" if row.weight_kg else "none"


def worked_out(row: EnergyProfile, weight_kg: float | None, today: date) -> int | None:
    """Mifflin-St Jeor resting energy x an ordinary day's activity, in kJ (rounded to 10). None until set up."""
    if not (row.height_cm and weight_kg and row.birth_year and row.body in BODIES):
        return None
    age = today.year - row.birth_year
    kcal = 10 * weight_kg + 6.25 * row.height_cm - 5 * age + (5 if row.body == "male" else -161)
    factor = ACTIVITY.get(row.activity, ACTIVITY["light"])[1]
    return int(round(kcal * factor * KCAL_TO_KJ / 10) * 10)


def _round(value: float) -> int:
    return int(round(value))


def words(left: float) -> str:
    """How much room is left, kindly. Never red, never a telling-off."""
    if left >= 2500:
        return "Room for a proper meal"
    if left >= 1000:
        return "Room for a decent snack"
    if left >= 300:
        return "Room for about a snack"
    if left > -300:
        return "Right about on budget"
    return "A bit over today. Tomorrow's a fresh start."


def gauge(session: Session, day: date) -> dict:
    row = profile(session)
    kilos, weight_from = weight(session, day)
    figured = worked_out(row, kilos, day)
    base = row.override_kj or figured or DEFAULT_BUDGET_KJ
    from . import gym
    from_watch = health.value(session, day, "workout_kj") or 0
    from_gym = gym.kj_on(session, day)
    burnt = max(from_watch, from_gym)  # the same workout may be in both, so never added together
    logged = sum(entry.kj for entry in _entries(session, day))
    from_health = health.value(session, day, "dietary_kj") or 0
    eaten, source = (logged, "app") if logged >= from_health else (from_health, "health")
    if not eaten:
        source = "none"
    top = base + burnt
    left = top - eaten
    return {
        "base_kj": _round(base), "worked_out_kj": figured, "override_kj": row.override_kj,
        "budget_from": "override" if row.override_kj else "worked_out" if figured else "default",
        "burnt_kj": _round(burnt), "burnt_from": "none" if not burnt else "gym" if from_gym > from_watch else "health",
        "max_kj": _round(top), "eaten_kj": _round(eaten),
        "logged_kj": _round(logged), "health_kj": _round(from_health), "eaten_from": source,
        "left_kj": _round(left), "words": words(left), "progress": round(min(eaten / top, 1.5), 3) if top else 0,
        "weight_kg": kilos, "weight_from": weight_from,
    }


def macros(session: Session, day: date, budget: dict) -> list[dict]:
    entries = _entries(session, day)
    top = budget["max_kj"]
    kilos = budget["weight_kg"]
    protein = PROTEIN_G_PER_KG * kilos if kilos else top * 0.2 / KJ_PER_G["protein"]
    fat = top * FAT_SHARE / KJ_PER_G["fat"]
    carbs = max(0.0, (top - protein * KJ_PER_G["protein"] - fat * KJ_PER_G["fat"]) / KJ_PER_G["carbs"])
    return [
        {"key": "protein", "label": "Protein", "eaten": _round(sum(e.protein_g for e in entries)), "target": _round(protein), "unit": "g"},
        {"key": "carbs", "label": "Carbs", "eaten": _round(sum(e.carbs_g for e in entries)), "target": _round(carbs), "unit": "g"},
        {"key": "fat", "label": "Fat", "eaten": _round(sum(e.fat_g for e in entries)), "target": _round(fat), "unit": "g"},
    ]


def profile_json(session: Session, today: date) -> dict:
    row = profile(session)
    kilos, weight_from = weight(session, today)
    return {"height_cm": row.height_cm, "weight_kg": row.weight_kg, "birth_year": row.birth_year, "body": row.body,
            "activity": row.activity, "override_kj": row.override_kj, "evening_check": row.evening_check,
            "latest_weight_kg": kilos, "weight_from": weight_from,
            "worked_out_kj": worked_out(row, kilos, today),
            "set_up": bool(row.override_kj or worked_out(row, kilos, today))}


# ---------------------------------------------------------------- foods

def food_json(row: Food, last_grams: float | None = None) -> dict:
    return {"id": row.id, "name": row.name, "brand": row.brand, "code": row.code, "kj_100g": row.kj_100g,
            "protein_100g": row.protein_100g, "carbs_100g": row.carbs_100g, "fat_100g": row.fat_100g,
            "serving_g": row.serving_g, "serving_label": row.serving_label, "favourite": row.favourite,
            "source": row.source, "last_grams": last_grams}


def _clean_food(data: dict) -> dict:
    name = (data.get("name") or "").strip()
    if not name:
        raise ValueError("Name the food.")
    kj = float(data.get("kj_100g") or 0)
    if not 0 <= kj <= 4000:
        raise ValueError("Kilojoules per 100 g should be between 0 and 4,000.")
    out = {"name": name[:200], "brand": (data.get("brand") or "").strip()[:120], "code": (data.get("code") or "").strip()[:40],
           "kj_100g": kj, "serving_label": (data.get("serving_label") or "").strip()[:60]}
    for key in ("protein_100g", "carbs_100g", "fat_100g"):
        value = float(data.get(key) or 0)
        if not 0 <= value <= 100:
            raise ValueError("Grams per 100 g should be between 0 and 100.")
        out[key] = value
    serving = data.get("serving_g")
    out["serving_g"] = float(serving) if serving and 0 < float(serving) <= 2000 else None
    return out


def save_food(session: Session, data: dict, source: str = "own") -> Food:
    """Keep a food: his own, or an Open Food Facts one he used (matched by barcode, so it's only stored once)."""
    clean = _clean_food(data)
    row = None
    if clean["code"]:
        row = session.exec(select(Food).where(Food.code == clean["code"])).first()
    if row is None:
        row = Food(room=ROOM, source=source if source in ("own", "off") else "own", **clean)
        session.add(row)
        session.commit()
        session.refresh(row)
    return row


def update_food(session: Session, row: Food, changes: dict) -> Food:
    if "favourite" in changes:
        row.favourite = bool(changes["favourite"])
    if "archived" in changes:
        row.archived = bool(changes["archived"])
    if any(key in changes for key in ("name", "kj_100g", "protein_100g", "carbs_100g", "fat_100g", "serving_g", "serving_label")):
        merged = {**food_json(row), **{key: value for key, value in changes.items() if value is not None}}
        for key, value in _clean_food(merged).items():
            if key != "code":
                setattr(row, key, value)
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def own_foods(session: Session, query: str, limit: int = 10) -> list[Food]:
    text = (query or "").strip()
    if not text:
        return []
    statement = select(Food).where(Food.archived.is_(False), Food.name.ilike(f"%{text}%"))
    rows = list(session.exec(statement.order_by(Food.favourite.desc(), Food.last_used_at.desc())).all())
    return rows[:limit]


def recent(session: Session, limit: int = RECENT) -> list[dict]:
    """Foods he logged lately, newest first, each with the amount he had last time."""
    seen: dict[int, float | None] = {}
    statement = (select(MealLog).where(MealLog.archived.is_(False), MealLog.food_id.is_not(None), MealLog.status == "logged")
                 .order_by(MealLog.created_at.desc()).limit(200))
    for entry in session.exec(statement).all():
        if entry.food_id not in seen:
            seen[entry.food_id] = entry.grams
        if len(seen) >= limit:
            break
    foods = {row.id: row for row in session.exec(select(Food).where(Food.id.in_(list(seen)))).all()} if seen else {}
    return [food_json(foods[food_id], grams) for food_id, grams in seen.items() if food_id in foods and not foods[food_id].archived]


def favourites(session: Session) -> list[dict]:
    return [food_json(row) for row in session.exec(select(Food).where(Food.favourite.is_(True), Food.archived.is_(False))
                                                   .order_by(Food.name)).all()]


# ---------------------------------------------------------------- the meal log

def meal_for(local: datetime) -> str:
    """The meal a log most likely belongs to, from the time of day."""
    minutes = local.hour * 60 + local.minute
    if minutes < 10 * 60 + 30:
        return "breakfast"
    if minutes < 15 * 60:
        return "lunch"
    if 17 * 60 <= minutes < 21 * 60 + 30:
        return "dinner"
    return "snack"


def _entries(session: Session, day: date) -> list[MealLog]:
    return list(session.exec(select(MealLog).where(MealLog.day == day, MealLog.archived.is_(False), MealLog.status == "logged")
                             .order_by(MealLog.created_at)).all())


def entry_json(row: MealLog) -> dict:
    return {"id": row.id, "day": row.day.isoformat(), "meal": row.meal, "name": row.name, "food_id": row.food_id,
            "recipe_id": row.recipe_id, "grams": row.grams, "kj": _round(row.kj), "protein_g": round(row.protein_g, 1),
            "carbs_g": round(row.carbs_g, 1), "fat_g": round(row.fat_g, 1), "status": row.status, "source": row.source}


# ---------------------------------------------------------------- meal photos (slice E)

PORTIONS = (0.25, 3.0)
SUGGESTION_DAYS = 2


def add_photo(session: Session, body: dict, now: datetime | None = None) -> MealLog:
    """Keep a meal photo as a suggestion that doesn't count yet. Safe to resend (client_id)."""
    from . import kitchen_photo, wardrobe
    now = now or _now()
    client_id = (body.get("client_id") or "").strip()
    if client_id:
        seen = session.exec(select(MealLog).where(MealLog.client_id == client_id)).first()
        if seen:
            return seen
    local = now.astimezone(day_context.zone_for(session))
    meal = body.get("meal") or meal_for(local)
    if meal not in MEAL_KEYS:
        raise ValueError("Pick breakfast, lunch, dinner or snacks.")
    day = body.get("day")
    day = date.fromisoformat(day) if isinstance(day, str) else day or local.date()
    name = wardrobe.save_photo(body.get("photo") or "", kitchen_photo.photo_dir())
    row = MealLog(day=day, meal=meal, name="Meal photo", status="suggested", source="photo", client_id=client_id,
                  photo=name, ai_state="reading" if kitchen_photo.enabled() else "waiting", room=ROOM, created_at=now)
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def accept(session: Session, row: MealLog, portion: float = 1, name: str | None = None, kj: float | None = None) -> MealLog:
    """Marcus accepts a photo guess: the portion slider scales it (or he types the kJ), and from now on it counts."""
    if row.status != "suggested":
        return row  # already accepted (a resend from the queue)
    if row.ai_state != "ready":
        raise ValueError("The Cook hasn't read this one yet. Log it by hand instead.")
    portion = float(portion or 1)
    if not PORTIONS[0] <= portion <= PORTIONS[1]:
        raise ValueError("That portion doesn't look right.")
    if kj is not None:
        if not 0 < float(kj) <= 40000:
            raise ValueError("Those kilojoules don't look right.")
        portion = float(kj) / row.kj if row.kj else 1  # his number wins; the macros follow it
    for key in ("kj", "protein_g", "carbs_g", "fat_g"):
        setattr(row, key, getattr(row, key) * portion)
    if kj is not None:
        row.kj = float(kj)
    if row.grams:
        row.grams = round(row.grams * portion, 1)
    if name and name.strip():
        row.name = name.strip()[:200]
    row.status = "logged"
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def suggestion_json(row: MealLog) -> dict:
    try:
        items = json.loads(row.ai_items or "[]")
    except json.JSONDecodeError:
        items = []
    return {**entry_json(row), "photo": f"api/v2/kitchen/photos/{row.photo}" if row.photo else None,
            "ai_state": row.ai_state or "waiting", "items": items if isinstance(items, list) else []}


def suggestions(session: Session, today: date) -> list[dict]:
    rows = session.exec(select(MealLog).where(MealLog.status == "suggested", MealLog.archived.is_(False),
                                              MealLog.day >= today - timedelta(days=SUGGESTION_DAYS - 1))
                        .order_by(MealLog.created_at)).all()
    return [suggestion_json(row) for row in rows]


# ---------------------------------------------------------------- dinner plan and groceries (slice E)

PLAN_DAYS = 7


def _plan_rows(session: Session, first: date, days: int = PLAN_DAYS) -> list[MealPlan]:
    return list(session.exec(select(MealPlan).where(MealPlan.archived.is_(False), MealPlan.day >= first,
                                                    MealPlan.day < first + timedelta(days=days))).all())


def set_plan(session: Session, day: date, recipe_id: int | None, serves: float = 1, now: datetime | None = None) -> MealPlan | None:
    """Plan one day's dinner from a saved meal, or clear it (recipe_id None). Resending the same thing changes nothing."""
    today = _today(session, now)
    if not today - timedelta(days=1) <= day < today + timedelta(days=28):
        raise ValueError("Plan from today up to four weeks ahead.")
    serves = float(serves or 1)
    if not 0.5 <= serves <= 12:
        raise ValueError("Serves should be between half and twelve.")
    current = session.exec(select(MealPlan).where(MealPlan.day == day, MealPlan.meal == "dinner",
                                                  MealPlan.archived.is_(False))).all()
    if recipe_id is not None:
        recipe = session.get(Recipe, int(recipe_id))
        if recipe is None or recipe.archived:
            raise LookupError("That meal isn't on the ship.")
    keep = None
    for row in current:
        if recipe_id is not None and row.recipe_id == recipe_id and keep is None:
            keep = row
            continue
        row.archived, row.updated_at = True, _now()  # hidden, not deleted
        session.add(row)
    if recipe_id is not None:
        keep = keep or MealPlan(day=day, recipe_id=int(recipe_id), room=ROOM)
        keep.serves, keep.updated_at = serves, _now()
        session.add(keep)
    session.commit()
    sync_groceries(session, today)
    return keep


def _amount(grams: float | None, times: int) -> str:
    if grams:
        return f"{grams / 1000:.1f} kg".replace(".0 kg", " kg") if grams >= 1000 else f"{int(round(grams / 10) * 10 or grams)} g"
    return f"for {times} dinner{'s' if times != 1 else ''}" if times > 1 else ""


def plan_needs(session: Session, today: date) -> dict[str, dict]:
    """What the planned dinners from today on need: foods added up by name (plain rules)."""
    needs: dict[str, dict] = {}
    for plan in _plan_rows(session, today):
        recipe = session.get(Recipe, plan.recipe_id)
        if recipe is None:
            continue
        share = plan.serves / max(recipe.serves, 1)
        for item in _items(recipe):
            name = str(item.get("name") or "").strip()
            if not name:
                continue
            key = name.lower()
            need = needs.setdefault(key, {"name": name, "grams": 0.0, "times": 0})
            need["grams"] += float(item.get("grams") or 0) * share
            need["times"] += 1
    return needs


def sync_groceries(session: Session, today: date) -> None:
    """Rebuild the plan's lines on the list. A line he ticked stays ticked; lines the plan no longer needs are hidden."""
    needs = plan_needs(session, today)
    rows = session.exec(select(GroceryItem).where(GroceryItem.from_plan.is_(True), GroceryItem.archived.is_(False))).all()
    seen = set()
    changed = False
    for row in rows:
        need = needs.get(row.key)
        if need is None or row.key in seen:
            row.archived, row.updated_at, changed = True, _now(), True
            session.add(row)
            continue
        seen.add(row.key)
        grams = round(need["grams"], 1) or None
        values = (need["name"], grams, _amount(grams, need["times"]))
        if (row.name, row.grams, row.amount) != values:
            row.name, row.grams, row.amount = values
            row.updated_at, changed = _now(), True
            session.add(row)
    for key, need in needs.items():
        if key not in seen:
            grams = round(need["grams"], 1) or None
            session.add(GroceryItem(name=need["name"], key=key, grams=grams, amount=_amount(grams, need["times"]),
                                    from_plan=True, source="plan", room=ROOM))
            changed = True
    if changed:
        session.commit()


def add_grocery(session: Session, name: str, amount: str = "", client_id: str = "") -> GroceryItem:
    client_id = (client_id or "").strip()
    if client_id:
        seen = session.exec(select(GroceryItem).where(GroceryItem.client_id == client_id)).first()
        if seen:
            return seen
    name = (name or "").strip()
    if not name:
        raise ValueError("Name the thing to buy.")
    row = GroceryItem(name=name[:200], key=name.lower()[:200], amount=(amount or "").strip()[:60], client_id=client_id,
                      room=ROOM)
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def change_grocery(session: Session, row: GroceryItem, changes: dict) -> GroceryItem:
    if changes.get("ticked") is not None:
        row.ticked = bool(changes["ticked"])
    if changes.get("archived") is not None:
        row.archived = bool(changes["archived"])
    row.updated_at = _now()
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def clear_ticked(session: Session) -> int:
    """Hide the ticked lines (bought). Plan lines come back only if a newly planned dinner needs them again."""
    rows = session.exec(select(GroceryItem).where(GroceryItem.ticked.is_(True), GroceryItem.archived.is_(False))).all()
    for row in rows:
        row.archived, row.updated_at = True, _now()
        session.add(row)
    session.commit()
    return len(rows)


def plan_json(session: Session, today: date) -> list[dict]:
    rows = {row.day: row for row in _plan_rows(session, today) if row.meal == "dinner"}
    days = []
    for offset in range(PLAN_DAYS):
        day = today + timedelta(days=offset)
        row = rows.get(day)
        recipe = session.get(Recipe, row.recipe_id) if row else None
        dinner = None
        if row and recipe:
            per_serve = recipe_json(recipe)["kj_per_serve"]
            dinner = {"id": row.id, "recipe_id": recipe.id, "name": recipe.name, "serves": row.serves, "kj_per_serve": per_serve}
        days.append({"day": day.isoformat(), "label": "Today" if offset == 0 else "Tomorrow" if offset == 1 else day.strftime("%a %-d"),
                     "dinner": dinner})
    return days


def groceries_json(session: Session) -> list[dict]:
    rows = session.exec(select(GroceryItem).where(GroceryItem.archived.is_(False))
                        .order_by(GroceryItem.ticked, GroceryItem.from_plan.desc(), GroceryItem.name)).all()
    return [{"id": row.id, "name": row.name, "amount": row.amount, "ticked": row.ticked, "from_plan": row.from_plan}
            for row in rows]


def _scaled(food: Food, grams: float) -> dict:
    share = grams / 100
    return {"kj": food.kj_100g * share, "protein_g": food.protein_100g * share, "carbs_g": food.carbs_100g * share,
            "fat_g": food.fat_100g * share}


def log(session: Session, body: dict, now: datetime | None = None) -> MealLog:
    """Log something eaten: a food (by id, or a new one to keep) and an amount, a saved meal, or a quick add (kJ only).
    Safe to resend from the offline queue (client_id)."""
    now = now or _now()
    client_id = (body.get("client_id") or "").strip()
    if client_id:
        seen = session.exec(select(MealLog).where(MealLog.client_id == client_id)).first()
        if seen:
            return seen
    local = now.astimezone(day_context.zone_for(session))
    day = body.get("day")
    day = date.fromisoformat(day) if isinstance(day, str) else day or local.date()
    meal = body.get("meal") or meal_for(local)
    if meal not in MEAL_KEYS:
        raise ValueError("Pick breakfast, lunch, dinner or snacks.")
    row = MealLog(day=day, meal=meal, client_id=client_id, room=ROOM)
    food = None
    if body.get("food_id"):
        food = session.get(Food, int(body["food_id"]))
        if food is None:
            raise LookupError("That food isn't on the ship.")
    elif body.get("food"):
        food = save_food(session, body["food"], source=body["food"].get("source") or "off")
    if food is not None:
        grams = body.get("grams")
        if not grams and body.get("servings") and food.serving_g:
            grams = float(body["servings"]) * food.serving_g
        grams = float(grams or food.serving_g or 100)
        if not 0 < grams <= 5000:
            raise ValueError("That amount doesn't look right.")
        row.food_id, row.name, row.grams, row.source = food.id, food.name, round(grams, 1), "phone"
        for key, value in _scaled(food, grams).items():
            setattr(row, key, value)
        food.last_used_at = now
        session.add(food)
    elif body.get("recipe_id"):
        recipe = session.get(Recipe, int(body["recipe_id"]))
        if recipe is None or recipe.archived:
            raise LookupError("That meal isn't on the ship.")
        portion = float(body.get("portion") or 1) / max(recipe.serves, 1)
        totals = recipe_totals(recipe)
        row.recipe_id, row.name, row.source = recipe.id, recipe.name, "meal"
        row.grams = round(totals["grams"] * portion, 1) if totals["grams"] else None
        for key in ("kj", "protein_g", "carbs_g", "fat_g"):
            setattr(row, key, totals[key] * portion)
    else:
        kj = float(body.get("kj") or 0)
        if not 0 < kj <= 40000:
            raise ValueError("Add the kilojoules.")
        row.name, row.kj, row.source = (body.get("name") or "Quick add").strip()[:200], kj, "quick"
        for key in ("protein_g", "carbs_g", "fat_g"):
            row_value = float(body.get(key) or 0)
            if not 0 <= row_value <= 1000:
                raise ValueError("Those grams don't look right.")
            setattr(row, key, row_value)
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def edit_entry(session: Session, row: MealLog, changes: dict) -> MealLog:
    if changes.get("meal") is not None:
        if changes["meal"] not in MEAL_KEYS:
            raise ValueError("Pick breakfast, lunch, dinner or snacks.")
        row.meal = changes["meal"]
    if changes.get("grams") is not None and row.food_id:
        grams = float(changes["grams"])
        if not 0 < grams <= 5000:
            raise ValueError("That amount doesn't look right.")
        food = session.get(Food, row.food_id)
        if food:
            row.grams = round(grams, 1)
            for key, value in _scaled(food, grams).items():
                setattr(row, key, value)
    if changes.get("archived") is not None:
        row.archived = bool(changes["archived"])
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


# ---------------------------------------------------------------- saved meals

def _items(recipe: Recipe) -> list[dict]:
    try:
        items = json.loads(recipe.items or "[]")
    except json.JSONDecodeError:
        return []
    return items if isinstance(items, list) else []


def recipe_totals(recipe: Recipe) -> dict:
    items = _items(recipe)
    return {key: sum(float(item.get(key) or 0) for item in items) for key in ("kj", "protein_g", "carbs_g", "fat_g", "grams")}


def recipe_json(recipe: Recipe) -> dict:
    totals = recipe_totals(recipe)
    serves = max(recipe.serves, 1)
    return {"id": recipe.id, "name": recipe.name, "serves": serves, "items": _items(recipe), "method": recipe.method,
            "kj_per_serve": _round(totals["kj"] / serves), "protein_per_serve": round(totals["protein_g"] / serves, 1)}


def save_meal_from_log(session: Session, day: date, meal: str, name: str) -> Recipe:
    """'Save as a meal': what he logged for one meal today, kept to log again in one tap."""
    name = (name or "").strip()
    if not name:
        raise ValueError("Name the meal.")
    entries = [entry for entry in _entries(session, day) if entry.meal == meal]
    if not entries:
        raise ValueError("Nothing logged for that meal yet.")
    items = [{"food_id": e.food_id, "name": e.name, "grams": e.grams, "kj": round(e.kj, 1), "protein_g": round(e.protein_g, 1),
              "carbs_g": round(e.carbs_g, 1), "fat_g": round(e.fat_g, 1)} for e in entries]
    recipe = Recipe(name=name[:200], items=json.dumps(items), serves=1, room=ROOM)
    session.add(recipe)
    session.commit()
    session.refresh(recipe)
    return recipe


def saved_meals(session: Session) -> list[dict]:
    return [recipe_json(row) for row in session.exec(select(Recipe).where(Recipe.archived.is_(False)).order_by(Recipe.name)).all()]


# ---------------------------------------------------------------- the screen

def screen(session: Session, now: datetime | None = None) -> dict:
    now = now or _now()
    today = _today(session, now)
    sync_groceries(session, today)  # yesterday's dinner no longer needs shopping for
    budget = gauge(session, today)
    entries = _entries(session, today)
    meals = []
    for key, label in MEALS:
        items = [entry_json(entry) for entry in entries if entry.meal == key]
        meals.append({"key": key, "label": label, "kj": sum(item["kj"] for item in items), "items": items})
    local = now.astimezone(day_context.zone_for(session))
    return {
        "date": today.isoformat(),
        "gauge": budget,
        "macros": macros(session, today, budget),
        "meals": meals,
        "suggested_meal": meal_for(local),
        "recent": recent(session),
        "favourites": favourites(session),
        "saved": saved_meals(session),
        "suggestions": suggestions(session, today),
        "photo_reader": _photo_reader(),
        "plan": plan_json(session, today),
        "groceries": groceries_json(session),
        "profile": profile_json(session, today),
        "activities": [{"key": key, "label": label} for key, (label, _) in ACTIVITY.items()],
        "generated_at": now.isoformat(),
    }


def _photo_reader() -> bool:
    from . import kitchen_photo
    return kitchen_photo.available()


def glance(session: Session) -> dict:
    """The carousel's line for the Kitchen."""
    today = _today(session)
    budget = gauge(session, today)
    if not profile_json(session, today)["set_up"] and not budget["eaten_kj"]:
        return {"line": "Set up your energy budget", "detail": "Then log food, no AI needed", "badge": 0, "highlights": []}
    left = budget["left_kj"]
    line = f"{left:,} kJ left" if left >= 0 else "A bit over today"
    highlights = [{"label": "Eaten", "value": f"{budget['eaten_kj']:,} kJ", "symbol": "fork.knife",
                   "progress": min(100, int(budget["progress"] * 100)), "cents": None}]
    if budget["burnt_kj"]:
        highlights.append({"label": "Burnt", "value": f"{budget['burnt_kj']:,} kJ", "symbol": "flame.fill", "progress": None, "cents": None})
    return {"line": line, "detail": budget["words"], "badge": 0, "highlights": highlights}


def chat_context(session: Session) -> str:
    """For the Cook's chat, only when asked about food or the budget."""
    today = _today(session)
    budget = gauge(session, today)
    eaten = ", ".join(f"{e.name} ({_round(e.kj)} kJ, {e.meal})" for e in _entries(session, today)) or "nothing logged yet"
    rings = "; ".join(f"{m['label']} {m['eaten']}/{m['target']} g" for m in macros(session, today, budget))
    return (f"Today's budget {budget['max_kj']:,} kJ (base {budget['base_kj']:,} + {budget['burnt_kj']:,} burnt in workouts). "
            f"Eaten {budget['eaten_kj']:,} kJ, {budget['left_kj']:,} kJ left ({budget['words'].lower()}). {rings}. "
            f"Logged today: {eaten}. Speak kindly about food; no guilt, no red.")


def evening_check_due(session: Session, now: datetime | None = None) -> bool:
    """The Cook's one optional evening question: on only if he switched it on, 7:30-9 pm, and no dinner logged yet."""
    now = now or _now()
    row = profile(session)
    if not row.evening_check:
        return False
    local = now.astimezone(day_context.zone_for(session))
    minutes = local.hour * 60 + local.minute
    if not 19 * 60 + 30 <= minutes < 21 * 60:
        return False
    return not any(entry.meal == "dinner" for entry in _entries(session, local.date()))
