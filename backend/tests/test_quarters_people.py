"""Phase 5 slice C: family and friends in the Quarters (people, catch-ups, key dates, gift ideas, get-togethers)."""
from datetime import date, datetime, timedelta, timezone

from sqlmodel import select

from app import quarters
from app.models import GiftIdea, KeyDate, Person
from tests.test_gym import TODAY, at
from tests.test_quarters import _setup
from tests.test_wardrobe import client, db  # noqa: F401


def test_next_on_handles_the_year_turn_and_leap_days():
    assert quarters.next_on(12, 7, TODAY) == TODAY
    assert quarters.next_on(1, 3, TODAY) == date(TODAY.year + 1, 1, 3)
    assert quarters.next_on(2, 29, date(2027, 1, 1)) == date(2027, 2, 28)
    assert quarters.next_on(2, 29, date(2028, 1, 1)) == date(2028, 2, 29)


def test_a_person_with_a_birthday_and_gift_ideas_in_one_save(db, client, monkeypatch):
    _setup(db, monkeypatch)
    body = {"client_id": "p1", "name": "Mum", "circle": "family", "relationship": "Mum", "catchup_days": 14,
            "birthday": {"month": 12, "day": 19, "year": 1966},
            "gifts": [{"client_id": "g1", "text": "Garden voucher", "price_cents": 5000}, {"client_id": "g2", "text": "Scarf"}]}
    person = client.put("/api/v2/quarters/people", json=body).json()
    assert person["birthday"] == {"month": 12, "day": 19, "year": 1966}
    assert person["next_birthday"] == "In 12 days (19 Dec) · turning 60"
    assert [gift["text"] for gift in person["gifts"]] == ["Garden voucher", "Scarf"]
    assert person["catchup"] == "Every fortnight" and person["in_touch"] == "Not logged yet"
    # Saving again with one gift bought and the other gone; a repeat never duplicates.
    body["gifts"] = [{"id": person["gifts"][0]["id"], "text": "Garden voucher", "status": "bought"}]
    client.put("/api/v2/quarters/people", json=body)
    gifts = db.exec(select(GiftIdea)).all()
    assert len(gifts) == 2 and {g.text: g.status for g in gifts} == {"Garden voucher": "bought", "Scarf": "removed"}
    assert len(db.exec(select(Person)).all()) == 1 and len(db.exec(select(KeyDate)).all()) == 1
    # No birthday any more: the date is hidden, not deleted.
    body.pop("birthday")
    assert client.put("/api/v2/quarters/people", json=body).json()["birthday"] is None
    assert db.exec(select(KeyDate)).one().archived


def test_key_dates_press_ahead_and_done_waits_for_next_year(db, monkeypatch):
    _setup(db, monkeypatch)
    tom = quarters.save_person(db, {"name": "Tom", "circle": "family", "relationship": "Brother",
                                    "birthday": {"month": 12, "day": 15}, "gifts": [{"text": "Book"}]})
    quarters.save_key_date(db, {"kind": "anniversary", "title": "Our anniversary", "month": 2, "day": 14, "year": 2018})
    [row] = [item for item in quarters.pressing(db, TODAY) if item["section"] == "people"]
    assert row["title"] == "Tom's birthday" and row["when"] == "In 8 days (15 Dec)" and row["person"] == "1 gift idea"
    assert row["overdue"] is False
    assert [item["title"] for item in quarters.starting_today(db, TODAY - timedelta(days=6))] == ["Tom's birthday"]
    assert quarters.done_from_key(db, f"keydate-{birthday_id(db, tom)}-2026-12-15")
    assert [item for item in quarters.pressing(db, TODAY) if item["section"] == "people"] == []
    # Next year it comes round again.
    assert any(item["title"] == "Tom's birthday" for item in quarters.pressing(db, date(TODAY.year + 1, 12, 10)))
    dates = quarters.people_json(db, TODAY)["dates"]
    assert [item["title"] for item in dates] == ["Tom's birthday", "Our anniversary"]
    assert dates[1]["when"].endswith("· 9 years")


def birthday_id(db, person: Person) -> int:
    return quarters.birthday_of(db, person).id


def test_a_catch_up_nudges_gently_and_in_touch_resets_it(db, client, monkeypatch):
    _setup(db, monkeypatch)
    sam = quarters.save_person(db, {"name": "Sam", "circle": "friend", "catchup_days": 21, "last_in_touch": (TODAY - timedelta(days=30)).isoformat()})
    quarters.save_person(db, {"name": "Jo", "circle": "friend", "catchup_days": 21, "last_in_touch": (TODAY - timedelta(days=3)).isoformat()})
    quarters.save_person(db, {"name": "Kim", "circle": "friend"})  # no rhythm, never nudged
    [row] = [item for item in quarters.pressing(db, TODAY) if item["kind"] == "catchup"]
    assert row["title"] == "Catch up with Sam" and row["when"] == "In touch 4 weeks ago" and row["overdue"] is False
    assert quarters.glance(db)["badge"] == 0  # catch-ups never count as overdue
    assert client.post(f"/api/v2/quarters/people/{sam.client_id or sam.id}/in-touch").json()["in_touch"] == "In touch today"
    assert [item for item in quarters.pressing(db, TODAY) if item["kind"] == "catchup"] == []


def test_a_new_person_with_a_rhythm_waits_a_full_round(db, monkeypatch):
    _setup(db, monkeypatch)
    quarters.save_person(db, {"name": "Ana", "circle": "friend", "catchup_days": 30}, now=at(9))
    assert quarters.pressing(db, TODAY) == []


def test_a_get_together_presses_then_counts_as_in_touch(db, client, monkeypatch):
    _setup(db, monkeypatch)
    client.put("/api/v2/quarters/people", json={"client_id": "p1", "name": "Tom", "catchup_days": 21})
    client.put("/api/v2/quarters/people", json={"client_id": "p2", "name": "Lucy", "circle": "friend"})
    dinner = client.put("/api/v2/quarters/gatherings", json={
        "client_id": "d1", "title": "Family dinner", "on": (TODAY + timedelta(days=1)).isoformat(), "at_time": "18:30",
        "people": ["p1", "p2", "p1"], "guests": [{"name": "Tom", "bringing": "Dessert"}, {"name": " "}]}).json()
    assert dinner["names"] == ["Tom", "Lucy"] and dinner["guests"] == [{"name": "Tom", "bringing": "Dessert"}]
    assert dinner["when"] == "Tomorrow at 18:30" or dinner["when"].startswith("Tomorrow")
    assert any(item["kind"] == "gathering" for item in quarters.pressing(db, TODAY))
    done = client.post("/api/v2/quarters/gatherings/d1/done").json()
    assert done["status"] == "done"
    tom = db.exec(select(Person).where(Person.name == "Tom")).one()
    assert tom.last_in_touch == TODAY  # a dinner logged early never counts as in touch in the future
    assert client.delete("/api/v2/quarters/people/p2").json() == {"ok": True}
    screen = client.get("/api/v2/quarters").json()
    assert [p["name"] for p in screen["people"]["people"]] == ["Tom"]
    assert screen["people"]["gatherings"][0]["names"] == ["Tom"]


def test_the_steward_sees_people_in_chat(db, monkeypatch):
    _setup(db, monkeypatch)
    quarters.save_person(db, {"name": "Tom", "relationship": "Brother", "catchup_days": 21, "birthday": {"month": 12, "day": 15}})
    context = quarters.chat_context(db)
    assert "Tom (Brother, not logged yet, every 3 weeks)" in context and "Tom's birthday (in 8 days (15 Dec))" in context


def test_a_date_can_name_a_person_made_offline(db, client, monkeypatch):
    _setup(db, monkeypatch)
    client.put("/api/v2/quarters/people", json={"client_id": "p1", "name": "Tom"})
    row = client.put("/api/v2/quarters/dates", json={"client_id": "k1", "kind": "anniversary", "person": "p1", "month": 3, "day": 2}).json()
    assert row["title"] == "Tom's anniversary" and row["person_name"] == "Tom" and row["person"].isdigit()
    again = client.put("/api/v2/quarters/dates", json={**row, "title": "Tom and Mia's wedding anniversary"}).json()
    assert again["title"] == "Tom and Mia's wedding anniversary" and again["person"] == row["person"]
    assert client.put("/api/v2/quarters/dates", json={"kind": "other", "month": 3, "day": 2}).status_code == 422
    assert client.post("/api/v2/quarters/dates/k1/done").json()["done"] is True
