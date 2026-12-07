"""Phase 4 slice F: the Gym's plan, fitting it to the day, logging and the next weight."""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlmodel import select

from app import approvals, day_context, gym, health, kitchen, observatory
from app.models import TrainingPlan, Workout
from tests.test_wardrobe import client, db  # noqa: F401

MEL = ZoneInfo("Australia/Melbourne")
TODAY = date(2026, 12, 7)  # a Monday


def at(hour: int, day: date = TODAY) -> datetime:
    return datetime(day.year, day.month, day.day, hour, tzinfo=MEL).astimezone(timezone.utc)


def _setup(db, monkeypatch):
    monkeypatch.setattr(day_context, "zone_for", lambda session: MEL)
    monkeypatch.setattr(gym, "_slot", lambda session, now, minutes, outdoor: (None, ""))


def _session(exercise: str, weight: float, reps: list[int], target: int = 8) -> list[dict]:
    return [{"exercise": exercise, "set_no": n + 1, "target_reps": target, "reps": r, "weight_kg": weight, "done": r > 0}
            for n, r in enumerate(reps)]


def test_next_weight_rules():
    assert gym.next_weight(40, 2.5, [])[:2] == (40, "start")
    assert gym.next_weight(40, 2.5, [(40, True)])[:2] == (40, "same")
    assert gym.next_weight(40, 2.5, [(40, True), (40, True)])[:2] == (42.5, "up")
    assert gym.next_weight(40, 2.5, [(40, True), (40, False), (40, True)])[:2] == (40, "same")  # not running
    assert gym.next_weight(40, 2.5, [(40, False), (40, False)])[:2] == (37.5, "down")
    assert gym.next_weight(40, 2.5, [(50, True), (50, True)])[:2] == (52.5, "up")  # follows what he lifted
    assert gym.next_weight(0, 0, [(0, True), (0, True)])[0] == 0  # bodyweight never moves


def test_starter_plan_rotates_and_overload_follows_logs(db, monkeypatch):
    _setup(db, monkeypatch)
    plan = gym.set_plan(db, gym.starter("gym", 3))
    assert [day["key"] for day in gym.plan_days(plan)] == ["A", "B", "R"]
    assert gym.next_day(db, plan)["name"] == "Upper body"
    for offset, client_id in ((0, "w1"), (2, "w2")):
        day = TODAY - timedelta(days=7 - offset)
        gym.save_workout(db, {"client_id": client_id, "day": day.isoformat(), "day_key": "A", "name": "Upper body", "minutes": 50,
                              "sets": _session("Bench press", 40, [8, 8, 8])})
    again = gym.save_workout(db, {"client_id": "w2", "day": TODAY.isoformat(), "sets": _session("Bench press", 40, [8])})
    assert len(db.exec(select(Workout)).all()) == 2 and again.day != TODAY  # a resend changes nothing
    assert gym.next_day(db, plan)["key"] == "B"
    bench = next(item for item in gym.suggestions(db, gym.plan_days(plan)[0]) if item["name"] == "Bench press")
    assert bench["weight_kg"] == 42.5 and bench["change"] == "up"
    try:
        gym.save_workout(db, {"sets": _session("Bench press", 40, [0])})
        assert False
    except ValueError:
        pass
    # A new plan archives the old one
    gym.set_plan(db, gym.starter("home", 2))
    assert len(db.exec(select(TrainingPlan).where(TrainingPlan.status == "archived")).all()) == 1


def test_fit_shortens_rests_and_counts_the_week(db, monkeypatch):
    _setup(db, monkeypatch)
    plan = gym.set_plan(db, gym.starter("gym", 2))
    assert gym.fit(db, plan, at(7))["status"] == "go"
    health.save_days(db, [{"day": TODAY.isoformat(), "kind": "sleep_minutes", "value": 300}], now=at(7))
    result = gym.fit(db, plan, at(8))
    assert result["status"] == "shorten" and "short night" in result["words"] and result["minutes"] == 35
    screen = gym.screen(db, at(8))
    assert all(item["sets"] == 2 for item in screen["next"]["exercises"] if item["sets"])  # one set fewer
    day_context.set_override(db, TODAY, "sick")
    assert gym.fit(db, plan, at(8))["status"] == "rest"
    day_context.set_override(db, TODAY, None)
    gym.skip(db, "A", client_id="s1", now=at(9))
    assert gym.fit(db, plan, at(9))["status"] == "skipped"
    assert gym.next_day(db, plan)["key"] == "A"  # a skip keeps the rotation
    tomorrow = TODAY + timedelta(days=1)
    for client_id, day in (("a", tomorrow), ("b", tomorrow + timedelta(days=1))):
        gym.save_workout(db, {"client_id": client_id, "day": day.isoformat(), "day_key": "A", "minutes": 40,
                              "sets": _session("Squat", 40, [8, 8])})
    result = gym.fit(db, plan, at(7, tomorrow + timedelta(days=2)))
    assert result["status"] == "rest" and result["done_this_week"] == 2


def test_low_energy_check_in_shortens(db, monkeypatch):
    _setup(db, monkeypatch)
    plan = gym.set_plan(db, gym.starter("home", 3))
    observatory.add_checkin(db, mood=3, energy=1, at=at(7))
    assert gym.fit(db, plan, at(8))["status"] == "shorten"


def test_workouts_feed_the_kitchen_and_the_coach_card(db, monkeypatch):
    _setup(db, monkeypatch)
    kitchen.set_profile(db, {"override_kj": 9000})
    gym.save_workout(db, {"client_id": "k", "day": TODAY.isoformat(), "kind": "run", "minutes": 30})
    burnt = round(gym.estimate_kj("run", 30, gym.DEFAULT_WEIGHT_KG))
    budget = kitchen.gauge(db, TODAY)
    assert budget["burnt_kj"] == kitchen._round(burnt) and budget["burnt_from"] == "gym"
    health.save_days(db, [{"day": TODAY.isoformat(), "kind": "workout_kj", "value": 3000}], now=at(9))
    assert kitchen.gauge(db, TODAY)["burnt_kj"] == 3000  # the larger, never both
    proposal = approvals.build_proposal(db, "propose_training_plan", {**gym.starter("gym", 3), "created_by": "Rafe"})
    assert proposal["summary"].startswith("Gym: New training plan")
    approvals.apply_action(db, proposal["action"])
    plan = gym.active_plan(db)
    assert plan.written_by == "Rafe" and plan.source == "crew"
    assert "error" in approvals.build_proposal(db, "propose_training_plan", {"name": "x", "days": []})
    assert "Plan 'Starter" in gym.chat_context(db)


def test_api_round_trip(client, db, monkeypatch):
    monkeypatch.setattr(gym, "_slot", lambda session, now, minutes, outdoor: (None, ""))
    data = client.get("/api/v2/gym").json()
    assert data["plan"] is None and data["next"] is None
    data = client.post("/api/v2/gym/plan/starter", json={"place": "gym", "days": 3}).json()
    nxt = data["next"]
    assert nxt["key"] == "A" and nxt["exercises"][0]["set_list"][0]["weight_kg"] == 40
    sets = [{"exercise": "Bench press", "set_no": 1, "target_reps": 8, "reps": 8, "weight_kg": 40, "done": True}]
    now = datetime.now(timezone.utc)
    data = client.post("/api/v2/gym/workouts", json={"client_id": "x", "day_key": "A", "name": "Upper body",
                                                     "started_at": (now - timedelta(minutes=45)).isoformat(),
                                                     "finished_at": now.isoformat(), "sets": sets}).json()
    assert data["recent"][0]["minutes"] == 45 and data["recent"][0]["sets_done"] == 1 and data["week"]["done"] == 1
    assert data["next"]["fit"]["status"] == "done"
    assert client.post("/api/v2/gym/workouts", json={"sets": []}).status_code == 422
    data = client.delete(f"/api/v2/gym/workouts/{data['recent'][0]['id']}").json()
    assert data["recent"] == []
    assert client.get("/api/v2/screens/carousel").status_code in (200, 404)
