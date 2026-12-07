"""Phase 4 plan editor: places and equipment, plans that fit them, editing in the app, and training somewhere else today."""
from sqlmodel import select

from app import gym, gym_library as lib
from app.models import GymPlace, TrainingPlan
from tests.test_gym import TODAY, _session, _setup, at
from tests.test_wardrobe import client, db  # noqa: F401


def names(day: dict) -> list[str]:
    return [item["name"] for item in day["exercises"]]


def test_starters_fit_the_kit_and_any_number_of_days():
    gym_a = gym.starter("gym", 3)["days"][0]
    assert names(gym_a) == ["Bench press", "Lat pulldown", "Dumbbell shoulder press", "Seated row"]
    home = gym.starter("home", 2)
    assert names(home["days"][0]) == ["Push-ups", "Goblet squat", "Dumbbell row", "Glute bridge", "Plank (seconds)"]
    one = gym.starter("home", 1, [], "home")
    assert len(one["days"]) == 1 and one["days"][0]["name"] == "Full body"
    assert all(lib.find(name)["needs"] == [] for name in names(one["days"][0]))  # nothing at all: bodyweight only
    six = gym.starter("gym", 6)
    assert [day["key"] for day in six["days"]] == ["A", "B", "R", "C", "D", "S"] and six["days_per_week"] == 6
    assert gym.starter("gym", 1)["days"][0]["name"] == "Full body"  # once a week is full body, even at a gym


def test_fit_day_swaps_what_the_place_lacks():
    day = gym.starter("gym", 2)["days"][0]
    fitted, swaps = lib.fit_day(day, ["dumbbells"])
    assert names(fitted) == ["Push-ups", "Table row", "Dumbbell shoulder press", "Dumbbell row"]
    assert swaps == ["Bench press → Push-ups", "Lat pulldown → Table row", "Seated row → Dumbbell row"]  # no pull-down: the nearest
    hotel, _ = lib.fit_day(gym.starter("gym", 2)["days"][1], [])
    assert names(hotel) == ["Bodyweight squat", "Single-leg hip hinge", "Split squat", "Plank (seconds)"]
    assert fitted["exercises"][0]["weight_kg"] == 0 and fitted["exercises"][0]["sets"] == 3
    pull_ups, _ = lib.fit_day({"key": "A", "exercises": [{"name": "Lat pulldown", "sets": 4, "reps": 12, "weight_kg": 35, "rest_s": 90}]}, ["pullup"])
    assert pull_ups["exercises"][0] == {**lib.as_exercise(lib.find("Pull-ups")), "sets": 4}  # his sets; bodyweight reps
    custom = {"key": "A", "name": "Mine", "kind": "strength", "exercises": [{"name": "Sled push", "sets": 3, "reps": 5}]}
    assert lib.fit_day(custom, [])[1] == []  # unknown exercises are left alone


def test_places_edit_the_plan_and_keep_old_versions(db, monkeypatch):
    _setup(db, monkeypatch)
    plan = gym.set_plan(db, gym.starter("gym", 3))
    assert {row.key for row in gym.places(db)} == {"gym", "home"}
    gym.save_workout(db, {"client_id": "w", "day": TODAY.isoformat(), "day_key": "A", "sets": _session("Bench press", 40, [8, 8, 8])})
    # His gym has no barbell or cable: the plan swaps what it can't do, in place, so the rotation carries on
    gym.save_place(db, {"key": "gym", "equipment": ["dumbbells", "bench", "machines", "pullup"]})
    plan = gym.active_plan(db)
    upper = gym.plan_days(plan)[0]
    assert names(upper) == ["Dumbbell bench press", "Pull-ups", "Dumbbell shoulder press", "Dumbbell row"]
    assert gym.next_day(db, plan)["key"] == "B"
    assert len(db.exec(select(TrainingPlan).where(TrainingPlan.status == "archived")).all()) == 1
    # The same edit again changes nothing and keeps no copy
    gym.save_place(db, {"key": "gym", "equipment": ["dumbbells", "bench", "machines", "pullup"]})
    assert len(db.exec(select(TrainingPlan).where(TrainingPlan.status == "archived")).all()) == 1
    # A new place, made on the phone, and a day there
    gym.save_place(db, {"key": "p1", "name": "Hotel", "kind": "home", "equipment": []})
    data = gym._plan_data(gym.active_plan(db))
    data["days"][1]["place"] = "p1"
    data["days_per_week"] = 2
    plan = gym.edit_plan(db, data)
    lower = gym.plan_days(plan)[1]
    assert all(lib.find(name)["needs"] == [] for name in names(lower) if lib.find(name))
    assert plan.days_per_week == 2
    # Removing the plan's place moves it to the first one left; the last place can't go
    gym.remove_place(db, "gym")
    assert gym.active_plan(db).place == "home"
    gym.remove_place(db, "p1")
    try:
        gym.remove_place(db, "home")
        assert False
    except ValueError:
        pass
    assert db.exec(select(GymPlace).where(GymPlace.key == "gym")).first().archived  # hidden, not deleted


def test_training_somewhere_else_today(db, monkeypatch):
    _setup(db, monkeypatch)
    gym.set_plan(db, gym.starter("gym", 2))
    nxt = gym.screen(db, at(8))["next"]
    assert nxt["place"]["key"] == "gym" and not nxt["place"]["picked"] and nxt["swaps"] == []
    gym.set_today_place(db, "home", now=at(8))
    nxt = gym.screen(db, at(9))["next"]
    assert nxt["place"]["name"] == "Home" and nxt["place"]["picked"]
    assert nxt["exercises"][0]["name"] == "Push-ups" and "Bench press → Push-ups" in nxt["swaps"]
    assert names(gym.plan_days(gym.active_plan(db))[0])[0] == "Bench press"  # the plan itself is unchanged
    tomorrow_screen = gym.screen(db, at(8, TODAY.replace(day=TODAY.day + 1)))
    assert not tomorrow_screen["next"]["place"]["picked"]  # today only
    gym.set_today_place(db, None, now=at(9))
    assert not gym.screen(db, at(9))["next"]["place"]["picked"]


def test_api_editor_round_trip(client, db, monkeypatch):
    monkeypatch.setattr(gym, "_slot", lambda session, now, minutes, outdoor: (None, ""))
    data = client.get("/api/v2/gym").json()
    assert [row["key"] for row in data["locations"]] == ["gym", "home"] and len(data["library"]) > 30
    data = client.put("/api/v2/gym/places", json={"key": "x1", "name": "Fitness First", "kind": "gym",
                                                   "equipment": ["barbell", "rack", "bench", "dumbbells"]}).json()
    assert data["locations"][-1]["name"] == "Fitness First"
    data = client.post("/api/v2/gym/plan/starter", json={"place": "x1", "days": 2}).json()
    plan = data["plan"]
    assert plan["name"] == "Starter: 2 days at Fitness First" and plan["place_label"] == "Fitness First"
    assert "Lat pulldown" not in [item["name"] for item in plan["days"][0]["exercises"]]
    days = plan["days"]
    days[0]["exercises"] = days[0]["exercises"][:2] + [{"name": "Dumbbell curl", "sets": 2, "reps": 12, "weight_kg": 8, "step_kg": 2}]
    days[0]["name"] = "Push and pull"
    data = client.put("/api/v2/gym/plan", json={"name": "My plan", "days_per_week": 2, "place": "x1", "days": days}).json()
    assert data["plan"]["name"] == "My plan" and data["plan"]["days"][0]["exercises"][-1]["name"] == "Dumbbell curl"
    assert data["plan"]["days"][0]["name"] == "Push and pull"
    assert client.put("/api/v2/gym/plan", json={"name": "x", "days": []}).status_code == 422
    data = client.post("/api/v2/gym/today", json={"place": "home"}).json()
    assert data["next"]["place"]["picked"] and any(row["today"] for row in data["locations"])
    assert client.delete("/api/v2/gym/places/x1").status_code == 200
    assert client.delete("/api/v2/gym/places/home").status_code == 200
    assert client.delete("/api/v2/gym/places/gym").status_code == 422
