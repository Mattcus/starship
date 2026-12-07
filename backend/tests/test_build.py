"""Phase 4 slice G: the build tracker (tape, weigh-ins, lifts, the estimate and the scale), workouts as wins, the Health goal."""
from datetime import date, timedelta

import pytest

from app import build, captains_log, gym, kitchen
from app.api.progress import goal_json
from app.models import BodyMeasure
from tests.test_gym import TODAY, _session, _setup, at
from tests.test_wardrobe import client, db  # noqa: F401


def test_navy_tape_and_lean_mass_formulas():
    fat = build.navy_body_fat("male", 180, 85, 38)
    assert fat == pytest.approx(16.1, abs=0.2)  # the imperial Navy formula gives 16.1 too
    assert build.navy_body_fat("female", 165, 75, 33, 98) == pytest.approx(28.0, abs=1.5)
    assert build.navy_body_fat("female", 165, 75, 33) is None  # needs hips
    assert build.navy_body_fat("male", 180, 30, 38) is None  # waist under neck makes no sense
    assert build.navy_body_fat("male", None, 85, 38) is None
    lean = build.lean_mass(80, fat)
    assert lean == pytest.approx(67.1, abs=0.2)
    assert build.ffmi(lean, 180) == pytest.approx(20.6, abs=0.3)


def test_lifts_scale_and_tiers():
    assert build.one_rep_max(100, 1) == 100
    assert build.one_rep_max(100, 5) == pytest.approx(116.7, abs=0.1)
    assert build.one_rep_max(0, 8) == 0
    assert build.lift_key("Bench press") == "bench" and build.lift_key("Dumbbell bench press") is None
    assert build.lift_key("Romanian deadlift") is None and build.lift_key("Deadlift") == "deadlift"
    anchors = (1.0, 1.5, 2.0)
    assert [build.position(v, anchors) for v in (0.4, 1.0, 1.5, 2.0, 3.0)] == [0, 33, 66, 100, 100]
    assert build.tier(10) == "Average" and build.tier(40) == "Athletic" and build.tier(70) == "Muscular"


def test_build_screen_trend_and_needs(db, monkeypatch):
    _setup(db, monkeypatch)
    monkeypatch.setattr(build, "_today", lambda session, now=None: TODAY)
    gym.set_plan(db, gym.starter("gym", 3))
    data = build.screen_json(db)
    assert data["score"] is None and data["needs"][:2] == ["height", "body"]
    kitchen.set_profile(db, {"height_cm": 180, "body": "male"})
    for weeks_back, waist in ((6, 90), (3, 88), (0, 85)):
        day = (TODAY - timedelta(weeks=weeks_back)).isoformat()
        build.add_measure(db, {"kind": "waist", "value": waist, "day": day, "client_id": f"w{weeks_back}"})
        build.add_measure(db, {"kind": "neck", "value": 38, "day": day})
        build.add_measure(db, {"kind": "weight", "value": 80, "day": day})
    build.add_measure(db, {"kind": "waist", "value": 85, "day": TODAY.isoformat(), "client_id": "w0"})  # a resend
    assert len(db.exec(__import__("sqlmodel").select(BodyMeasure).where(BodyMeasure.kind == "waist")).all()) == 3
    gym.save_workout(db, {"client_id": "a", "day": (TODAY - timedelta(days=2)).isoformat(), "name": "Upper body",
                          "sets": _session("Bench press", 80, [5, 5, 5], target=5)})
    data = build.screen_json(db)
    assert data["needs"] == []
    assert data["estimate"]["body_fat"] == pytest.approx(16.1, abs=0.2)
    assert data["score"] is not None and data["tier"] in {"Average", "Athletic", "Muscular"}
    assert [part["key"] for part in data["parts"]] == ["lean", "strength", "consistency"]
    assert data["lifts"][0]["key"] == "bench" and data["lifts"][0]["max_kg"] == 93.5
    assert data["direction"] == "up"  # a smaller waist and a new lift
    waist = next(row for row in data["measures"] if row["kind"] == "waist")
    assert waist["value"] == 85 and waist["change"] == -5  # against 4 weeks back (90)
    with pytest.raises(ValueError):
        build.add_measure(db, {"kind": "waist", "value": 500})
    with pytest.raises(ValueError):
        build.add_measure(db, {"kind": "shoe", "value": 10})
    assert kitchen.profile(db).weight_kg == 80  # a weigh-in feeds the Kitchen


def test_workouts_are_wins_and_fill_the_health_goal(db, monkeypatch):
    _setup(db, monkeypatch)
    gym.set_plan(db, gym.starter("gym", 3))
    gym.save_workout(db, {"client_id": "a", "day": TODAY.isoformat(), "name": "Upper body", "minutes": 50,
                          "sets": _session("Bench press", 40, [8])})
    wins = captains_log.collect(db, TODAY - timedelta(days=1), TODAY)
    assert any(win["kind"] == "workout" and win["title"] == "Trained: Upper body" for win in wins)
    goal = build.add_goal(db)
    assert build.add_goal(db).id == goal.id  # one tap twice makes one goal
    assert goal.title == "Train 3 times a week" and goal.area == "wellbeing"
    shown = goal_json(db, goal, [], TODAY)
    assert shown["current_value"] == 1 and shown["progress_percent"] == 33
    gym.set_plan(db, gym.starter("home", 2))
    db.refresh(goal)
    assert goal.target_value == 2 and goal.title == "Train 2 times a week"


def test_build_routes(client, db, monkeypatch):
    _setup(db, monkeypatch)
    data = client.post("/api/v2/gym/body", json={"height_cm": 178, "body": "male"}).json()
    assert data["build"]["estimate"]["height_cm"] == 178
    data = client.post("/api/v2/gym/measures", json={"client_id": "m1", "kind": "waist", "value": 86}).json()
    waist = next(row for row in data["build"]["measures"] if row["kind"] == "waist")
    assert waist["value"] == 86 and waist["last_id"]
    assert client.post("/api/v2/gym/measures", json={"kind": "waist", "value": 5}).status_code == 422
    data = client.delete(f"/api/v2/gym/measures/{waist['last_id']}").json()
    assert not any(row["kind"] == "waist" for row in data["build"]["measures"])
    assert client.post("/api/v2/gym/goal").json()["build"]["goal_on_bridge"] is True
    assert client.post("/api/v2/gym/body", json={"height_cm": 20}).status_code == 422
