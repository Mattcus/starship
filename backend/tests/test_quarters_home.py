"""Phase 5 slice B: the home in the Quarters (jobs, projects, wishlist, warranties, shopping)."""
from datetime import date, timedelta

from app import bridge_plan, kitchen, quarters
from app.models import Goal, HomeJob, WishItem
from tests.test_gym import TODAY, at
from tests.test_quarters import _setup
from tests.test_wardrobe import client, db  # noqa: F401


def test_a_job_keeps_its_rhythm_when_done(db, monkeypatch):
    _setup(db, monkeypatch)
    bins = quarters.save_job(db, {"title": "Bins out", "every_days": 7, "next_due": (TODAY + timedelta(days=1)).isoformat(), "evening_before": True})
    assert quarters.job_done(db, bins, at(19)).next_due == TODAY + timedelta(days=8)  # out the night before: next week's
    mow = quarters.save_job(db, {"title": "Mow", "every_days": 14, "next_due": (TODAY - timedelta(days=20)).isoformat()})
    assert quarters.job_done(db, mow, at(9)).next_due == TODAY + timedelta(days=8)  # late: the next date on its rhythm
    assert quarters.job_json(mow, TODAY)["every"] == "Every fortnight"
    assert quarters.every_words(21) == "Every 3 weeks"


def test_jobs_and_warranties_join_the_pressing_list(db, monkeypatch):
    _setup(db, monkeypatch)
    quarters.save_job(db, {"title": "Smoke alarms", "every_days": 365, "next_due": (TODAY - timedelta(days=1)).isoformat()})
    quarters.save_job(db, {"title": "Filters", "every_days": 91, "next_due": (TODAY + timedelta(days=9)).isoformat(), "warn_days": 3})
    quarters.save_warranty(db, {"item": "Fridge", "bought_at": "The Good Guys", "ends_on": (TODAY + timedelta(days=12)).isoformat()})
    quarters.save_warranty(db, {"item": "TV", "ends_on": (TODAY + timedelta(days=200)).isoformat()})
    rows = quarters.pressing(db, TODAY)
    assert [row["title"] for row in rows] == ["Smoke alarms", "Warranty: Fridge"]
    assert rows[1]["when"] == "Ends in 12 days (19 Dec)"
    assert quarters.starting_today(db, TODAY) == []  # home jobs never become a message


def test_bin_night_takes_a_bridge_slot_the_evening_before(db, client, monkeypatch):
    _setup(db, monkeypatch)
    monkeypatch.setattr("app.crew_life.local_today", lambda session: TODAY)
    bins = quarters.save_job(db, {"title": "Bins out", "every_days": 7, "next_due": (TODAY + timedelta(days=1)).isoformat(), "evening_before": True})
    assert quarters.bridge_candidates(db, TODAY, at(10)) == []  # not before the evening, and tomorrow isn't pressing yet
    [row] = quarters.bridge_candidates(db, TODAY, at(18))
    assert row["title"] == "Bins out tonight" and row["base"] == 75.0
    response = client.post("/api/v2/suggestions/answer", json={"key": row["key"], "kind": "admin", "response": "done"})
    assert response.status_code == 200
    db.refresh(bins)
    assert bins.next_due == TODAY + timedelta(days=8)


def test_projects_wishes_and_a_savings_goal(db, client, monkeypatch):
    _setup(db, monkeypatch)
    project = client.put("/api/v2/quarters/projects", json={"client_id": "p1", "title": "Paint the study",
                                                             "steps": [{"text": "Pick a colour", "done": True}, {"text": "Buy paint"}, {"text": " "}]}).json()
    assert project["done_steps"] == 1 and project["next_step"] == "Buy paint" and len(project["steps"]) == 2
    wish = client.put("/api/v2/quarters/wishes", json={"client_id": "w1", "title": "Outdoor setting", "price_cents": 89900}).json()
    assert wish["for_person"] == "home" and wish["goal_id"] is None
    assert client.post("/api/v2/quarters/wishes/w1/goal").json()["saved_cents"] == 0
    goal = db.exec(__import__("sqlmodel").select(Goal).where(Goal.title == "Save for Outdoor setting")).one()
    assert goal.target_value == 899.0 and goal.area == "money"
    client.post("/api/v2/quarters/wishes/w1/goal")  # a repeat makes no second goal
    assert len(db.exec(__import__("sqlmodel").select(Goal)).all()) == 1
    client.put("/api/v2/quarters/wishes", json={"client_id": "w2", "title": "Lamp"})
    assert client.post("/api/v2/quarters/wishes/w2/goal").status_code == 422  # no price, no goal
    assert client.delete("/api/v2/quarters/wishes/w2").json() == {"ok": True}
    assert db.exec(__import__("sqlmodel").select(WishItem).where(WishItem.client_id == "w2")).one().status == "removed"
    screen = client.get("/api/v2/quarters").json()["home"]
    assert [row["title"] for row in screen["wishes"]] == ["Outdoor setting"] and screen["projects"][0]["title"] == "Paint the study"


def test_one_shopping_list_with_the_kitchens_groceries(db, client, monkeypatch):
    _setup(db, monkeypatch)
    kitchen.add_grocery(db, "Milk", "2 L")
    first = client.post("/api/v2/quarters/shopping", json={"client_id": "s1", "name": "Light globes", "amount": "4"}).json()
    again = client.post("/api/v2/quarters/shopping", json={"client_id": "s1", "name": "Light globes"}).json()
    assert first["id"] == again["id"]
    client.patch("/api/v2/quarters/shopping/s1", json={"ticked": True})
    home = client.get("/api/v2/quarters").json()["home"]
    assert home["shopping"][0]["ticked"] and [row["name"] for row in home["groceries"]] == ["Milk"]
    assert client.post("/api/v2/quarters/shopping/clear-ticked").json() == {"cleared": 1}
    assert client.get("/api/v2/quarters").json()["home"]["shopping"] == []


def test_jobs_save_and_hide_from_the_app(db, client, monkeypatch):
    _setup(db, monkeypatch)
    job = client.put("/api/v2/quarters/jobs", json={"client_id": "j1", "title": "Gutters", "every_days": 182}).json()
    assert job["next_due"] == TODAY.isoformat() and job["every"] == "Every 6 months"
    assert client.post("/api/v2/quarters/jobs/j1/done").json()["next_due"] == (TODAY + timedelta(days=182)).isoformat()
    assert client.put("/api/v2/quarters/jobs", json={"title": ""}).status_code == 422
    client.delete("/api/v2/quarters/jobs/j1")
    assert db.get(HomeJob, job["id"]).archived and client.get("/api/v2/quarters").json()["home"]["jobs"] == []
    assert any(row["kind"] == "admin" for row in bridge_plan.candidates(db, TODAY)) is False
