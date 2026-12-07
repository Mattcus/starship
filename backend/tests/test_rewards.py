"""Phase 5 slice I: goal rewards (trophies and badges by plain rules, unlocks, decorations, optional treats)."""
from datetime import date

from sqlmodel import select

from app import crew_life, rewards
from app.models import FinancialProfile, Goal, Habit, Project, ReceivedIncome, Skill, Trophy, Unlock, Workout
from tests.test_gym import TODAY
from tests.test_wardrobe import client, db  # noqa: F401


def _today(monkeypatch):
    monkeypatch.setattr(crew_life, "local_today", lambda session: TODAY)


def test_trophies_are_awarded_once_each_with_the_next_unlock(db, monkeypatch):
    _today(monkeypatch)
    db.add(Project(title="Finish the EP", status="done", quest_type="main", room="studio"))
    db.add(Project(title="Still going", status="active"))
    db.add(Project(title="Day job", status="done", is_day_job=True))
    db.add(Goal(title="Run 10k", status="achieved"))
    db.add(Habit(title="Stretch", best_streak=31))
    db.add(Skill(title="Guitar", level=5))
    for day in range(10):
        db.add(Workout(day=date(2026, 11, 20 + day), status="done"))
    db.commit()

    awarded = rewards.check(db)
    keys = {row.key for row in awarded}
    assert {"goal:1", "habit:1:7", "habit:1:30", "skill:1:5", "workouts:10"} <= keys
    assert any(key.startswith("quest:") for key in keys) and len([k for k in keys if k.startswith("quest:")]) == 1
    quest = next(row for row in awarded if row.key.startswith("quest:"))
    assert (quest.tier, quest.detail) == ("gold", "Finished the main quest")
    tenth = next(row for row in awarded if row.key == "workouts:10")
    assert tenth.earned_on == date(2026, 11, 29)
    # Unlocks come in catalogue order, oldest trophy first
    unlocks = db.exec(select(Unlock).order_by(Unlock.id)).all()
    assert [row.key for row in unlocks] == [item["key"] for item in rewards.CATALOGUE[:len(awarded)]]
    assert all(row.unlock_key for row in awarded)
    # Running again awards nothing new; undoing the habit keeps the badge
    db.get(Habit, 1).best_streak = 0
    db.commit()
    assert rewards.check(db) == []
    assert len(db.exec(select(Trophy)).all()) == len(awarded)


def test_the_screen_and_marking_seen(client, db, monkeypatch):
    _today(monkeypatch)
    db.add(Goal(title="Run 10k", status="achieved"))
    db.commit()
    screen = client.get("/api/v2/rewards").json()
    assert screen["counts"] == {"trophies": 1, "badges": 0, "new": 1}
    assert screen["trophies"][0]["unlock"] == {"key": "decor:plant", "label": "Potted plant"}
    assert screen["next_unlock"]["key"] == "avatar:headwear:captain"
    assert screen["treats_on"] is False and screen["treats"] == [] and screen["budget"] is None
    assert client.post("/api/v2/rewards/seen").json() == {"marked": 1}
    assert client.get("/api/v2/bridge").json()["trophies"] == {"total": 1, "new": 0}


def test_decorations_go_in_rooms_two_at_a_time(client, db, monkeypatch):
    _today(monkeypatch)
    for index in range(5):
        db.add(Goal(title=f"Goal {index}", status="achieved"))
    db.commit()
    rewards.check(db)
    decor = [row.key for row in db.exec(select(Unlock).where(Unlock.kind == "decor")).all()]
    assert decor == ["decor:plant", "decor:lamp", "decor:rug"]
    assert client.put("/api/v2/rewards/decor/decor:plant", json={"room": "observatory"}).json()["room"] == "observatory"
    client.put("/api/v2/rewards/decor/decor:lamp", json={"room": "observatory"})
    full = client.put("/api/v2/rewards/decor/decor:rug", json={"room": "observatory"})
    assert full.status_code == 422 and "2 pieces" in full.json()["detail"]
    assert client.put("/api/v2/rewards/decor/decor:globe", json={"room": "observatory"}).status_code == 404
    assert client.put("/api/v2/rewards/decor/decor:plant", json={"room": "nowhere"}).status_code == 422
    assert rewards.decor_by_room(db) == {"observatory": [{"key": "plant", "spot": 0}, {"key": "lamp", "spot": 1}]}
    client.put("/api/v2/rewards/decor/decor:plant", json={"room": ""})
    assert rewards.decor_by_room(db) == {"observatory": [{"key": "lamp", "spot": 0}]}
    assert rewards.avatar_options(db) == ["headwear:captain", "collarColor:silver"]


def test_treats_are_off_by_default_and_earned_when_the_quest_is_done(client, db, monkeypatch):
    _today(monkeypatch)
    quest = Project(title="Finish the EP", status="active")
    db.add(quest)
    db.add(FinancialProfile(id=1, tax_set_aside_percent=25))
    db.commit()
    db.add(ReceivedIncome(project_id=quest.id, amount_cents=40000, received_on=date(2026, 12, 2)))
    db.commit()
    assert client.put("/api/v2/rewards/treats-on", json={"on": True}).json() == {"treats_on": True}
    missing = client.put("/api/v2/rewards/treats", json={"title": "Headphones", "for_kind": "quest"})
    assert missing.status_code == 422
    treat = client.put("/api/v2/rewards/treats", json={"client_id": "t1", "title": "New headphones", "for_kind": "quest",
                                                       "for_id": quest.id, "cost_cents": 25000}).json()
    assert (treat["status"], treat["for_title"], treat["budget_fits"]) == ("waiting", "Finish the EP", True)
    assert treat["budget_words"] == "Fits: $300 spare this month"
    pricey = client.put("/api/v2/rewards/treats", json={"client_id": "t2", "title": "Synth", "for_title": "Play a gig",
                                                        "cost_cents": 90000}).json()
    assert (pricey["for_kind"], pricey["budget_fits"]) == ("other", False)
    quest.status = "done"
    db.add(quest)
    db.commit()
    screen = client.get("/api/v2/rewards").json()
    assert [row["status"] for row in screen["treats"]] == ["earned", "waiting"]
    assert screen["budget"]["spare_cents"] == 30000
    # Having it counts against this month's spare money
    had = client.put("/api/v2/rewards/treats", json={"client_id": "t1", "title": "New headphones", "for_kind": "quest",
                                                     "for_id": quest.id, "cost_cents": 25000, "status": "had"}).json()
    assert had["status"] == "had" and had["had_on"] == TODAY.isoformat()
    assert client.get("/api/v2/rewards").json()["budget"]["spare_cents"] == 5000
    client.delete("/api/v2/rewards/treats/t2")
    client.put("/api/v2/rewards/treats-on", json={"on": False})
    assert client.get("/api/v2/rewards").json()["treats"] == []


def test_carousel_shows_decorations(client, db, monkeypatch):
    _today(monkeypatch)
    db.add(Goal(title="Run 10k", status="achieved"))
    db.commit()
    rewards.check(db)
    rewards.place(db, "decor:plant", "gym")
    rooms = client.get("/api/v2/carousel").json()["rooms"]
    assert next(room for room in rooms if room["key"] == "gym")["decor"] == [{"key": "plant", "spot": 0}]
