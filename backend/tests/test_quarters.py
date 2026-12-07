"""Phase 5 slice A: life admin in the Quarters and the pressing list."""
import json
from datetime import date, timedelta

from app import bridge_plan, day_context, quarters
from app.models import AdminItem, Room
from tests.test_gym import MEL, TODAY, at
from tests.test_wardrobe import client, db  # noqa: F401


def _setup(db, monkeypatch):
    monkeypatch.setattr(day_context, "zone_for", lambda session: MEL)
    monkeypatch.setattr(quarters, "_now", lambda: at(9))


def test_seed_opens_the_quarters_once(db):
    assert quarters.seed(db) is True
    room = db.get(Room, "quarters")
    assert (room.state, room.setup_status, json.loads(room.modules)) == ("on", "done", ["quarters"])
    assert quarters.seed(db) is False


def test_months_roll_on_and_keep_the_month_end():
    assert quarters.add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert quarters.add_months(date(2026, 11, 15), 12) == date(2027, 11, 15)
    assert quarters.add_months(date(2026, 12, 7), 3) == date(2027, 3, 7)


def test_pressing_list_by_warning_window(db, monkeypatch):
    _setup(db, monkeypatch)
    rego = quarters.save_item(db, {"client_id": "a", "kind": "renewal", "title": "Car rego", "person": "Car",
                                   "due": (TODAY + timedelta(days=20)).isoformat(), "repeat_months": 12})
    assert rego.warn_days == 30  # a renewal warns a month ahead by default
    quarters.save_item(db, {"kind": "appointment", "title": "Dentist", "due": (TODAY + timedelta(days=5)).isoformat(), "due_time": "15:30"})
    quarters.save_item(db, {"kind": "appointment", "title": "GP", "due": (TODAY + timedelta(days=1)).isoformat(), "due_time": "9:05"})
    quarters.save_item(db, {"kind": "enrolment", "title": "Kinder 2028", "due": (TODAY - timedelta(days=2)).isoformat()})
    quarters.save_item(db, {"kind": "document", "title": "Passports", "kept_at": "Filing cabinet, top drawer", "due": ""})
    rows = quarters.pressing(db, TODAY)
    assert [row["title"] for row in rows] == ["Kinder 2028", "GP", "Car rego"]  # the dentist is 5 days off, warned 2 ahead
    assert rows[0]["when"] == "2 days overdue" and rows[0]["overdue"]
    assert rows[1]["when"] == "Tomorrow at 9:05 am"
    assert quarters.glance(db)["line"] == "3 things pressing" and quarters.glance(db)["badge"] == 1
    screen = quarters.screen(db)
    assert screen["admin"][0]["title"] == "Kinder 2028" and screen["admin"][-1]["title"] == "Passports"
    assert screen["admin"][-1]["due"] is None and not screen["admin"][-1]["pressing"]


def test_done_rolls_a_renewal_on_and_finishes_the_rest(db, monkeypatch):
    _setup(db, monkeypatch)
    rego = quarters.save_item(db, {"kind": "renewal", "title": "Car rego", "due": (TODAY - timedelta(days=3)).isoformat(), "repeat_months": 12})
    rego = quarters.mark_done(db, rego, at(9))
    assert (rego.status, rego.due, rego.done_on) == ("open", date(2027, 12, 4), TODAY)
    early = quarters.save_item(db, {"kind": "renewal", "title": "Insurance", "due": (TODAY + timedelta(days=20)).isoformat(), "repeat_months": 12})
    assert quarters.mark_done(db, early, at(9)).due == date(2027, 12, 27)  # paid early: next year's
    dentist = quarters.save_item(db, {"kind": "appointment", "title": "Dentist", "due": TODAY.isoformat()})
    assert quarters.mark_done(db, dentist, at(9)).status == "done"
    assert quarters.pressing(db, TODAY) == []
    assert quarters.glance(db)["line"] == "Nothing pressing"


def test_the_top_item_takes_a_bridge_slot_and_done_ticks_it(db, client, monkeypatch):
    _setup(db, monkeypatch)
    monkeypatch.setattr(quarters, "_today", lambda session, now=None: TODAY)
    monkeypatch.setattr("app.crew_life.local_today", lambda session: TODAY)
    quarters.save_item(db, {"kind": "renewal", "title": "Home insurance", "due": (TODAY + timedelta(days=10)).isoformat()})
    late = quarters.save_item(db, {"kind": "renewal", "title": "Licence", "due": (TODAY - timedelta(days=1)).isoformat()})
    found = quarters.bridge_candidates(db, TODAY)
    assert len(found) == 1 and found[0]["title"] == "Licence" and found[0]["kind"] == "admin"
    assert any(row["kind"] == "admin" for row in bridge_plan.candidates(db, TODAY))
    response = client.post("/api/v2/suggestions/answer", json={"key": found[0]["key"], "kind": "admin", "response": "done"})
    assert response.status_code == 200
    db.refresh(late)
    assert late.status == "done"


def test_the_app_adds_edits_and_removes_safely(db, client, monkeypatch):
    _setup(db, monkeypatch)
    body = {"client_id": "phone-1", "kind": "appointment", "title": "Dentist", "due": TODAY.isoformat(), "due_time": "14:00", "place": "Smile Co"}
    first = client.put("/api/v2/quarters/admin", json=body).json()
    again = client.put("/api/v2/quarters/admin", json={**body, "title": "Dentist check-up"}).json()
    assert first["id"] == again["id"] and again["title"] == "Dentist check-up" and again["warn_days"] == 2
    assert client.put("/api/v2/quarters/admin", json={"title": " "}).status_code == 422
    screen = client.get("/api/v2/quarters").json()
    assert [row["title"] for row in screen["pressing"]] == ["Dentist check-up"] and len(screen["kinds"]) == 4
    assert client.post("/api/v2/quarters/admin/phone-1/done").json()["status"] == "done"
    assert client.delete("/api/v2/quarters/admin/phone-1").json() == {"ok": True}
    assert client.delete("/api/v2/quarters/admin/phone-1").json() == {"ok": True}  # a repeat from the queue
    assert db.get(AdminItem, first["id"]).archived and client.get("/api/v2/quarters").json()["admin"] == []
    quarters.seed(db)
    glance = next(room for room in client.get("/api/v2/carousel").json()["rooms"] if room["key"] == "quarters")["glance"]
    assert glance["line"] == "Nothing pressing"


def test_starting_today_is_mentioned_once(db, monkeypatch):
    _setup(db, monkeypatch)
    quarters.save_item(db, {"kind": "renewal", "title": "Passport", "due": (TODAY + timedelta(days=30)).isoformat()})
    quarters.save_item(db, {"kind": "renewal", "title": "Rego", "due": (TODAY + timedelta(days=12)).isoformat()})
    assert [row["title"] for row in quarters.starting_today(db, TODAY)] == ["Passport"]  # rego started pressing days ago
