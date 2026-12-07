"""Phase 5 slice F: trips in the Quarters (a goal with a budget, bookings, packing, the Stylist's picks, an itinerary)."""
from datetime import timedelta

from sqlmodel import select

from app import outfits, quarters
from app.models import Goal, ProposedBlock, TripItem
from tests.test_gym import TODAY
from tests.test_outfits import closet, piece  # noqa: F401
from tests.test_quarters import _setup
from tests.test_wardrobe import client, db  # noqa: F401

START = TODAY + timedelta(days=20)


def _trip(client, **extra):
    body = {"client_id": "trip-1", "title": "Noosa", "place": "Noosa Heads", "starts": START.isoformat(),
            "ends": (START + timedelta(days=5)).isoformat(), "budget_cents": 300000, **extra}
    return client.put("/api/v2/quarters/trips", json=body).json()


def test_a_trip_starts_with_a_booking_checklist_and_saves_in_the_vault(db, client, monkeypatch):
    _setup(db, monkeypatch)
    trip = _trip(client)
    assert trip["when"] == "In 20 days" and trip["nights"] == 5
    assert [item["title"] for item in trip["bookings"]] == list(quarters.BOOKINGS)
    _trip(client)  # a repeat from the phone changes nothing
    assert len(db.exec(select(TripItem)).all()) == len(quarters.BOOKINGS)
    assert client.put("/api/v2/quarters/trips", json={"title": "Back to front", "starts": START.isoformat(),
                                                      "ends": TODAY.isoformat()}).status_code == 422
    saved = client.post(f"/api/v2/quarters/trips/{trip['id']}/goal").json()
    goal = db.get(Goal, saved["goal_id"])
    assert (goal.title, goal.target_value, goal.room, goal.target_date) == ("Trip: Noosa", 3000.0, "vault", START)
    assert client.post(f"/api/v2/quarters/trips/{trip['id']}/goal").json()["goal_id"] == goal.id  # made once
    _trip(client, budget_cents=350000)
    db.refresh(goal)
    assert goal.target_value == 3500.0  # the goal follows the budget


def test_bookings_press_gently_in_the_month_before(db, client, monkeypatch):
    _setup(db, monkeypatch)
    trip = _trip(client)
    rows = [row for row in client.get("/api/v2/quarters").json()["pressing"] if row["section"] == "trips"]
    assert [row["title"] for row in rows] == ["5 bookings left for Noosa"] and not rows[0]["overdue"]
    for item in trip["bookings"][:4]:
        client.post(f"/api/v2/quarters/tripitems/{item['id']}/tick", json={"done": True})
    client.post(f"/api/v2/quarters/tripitems/{trip['bookings'][3]['id']}/tick", json={"done": True})  # safe to repeat
    screen = client.get("/api/v2/quarters").json()
    assert [row["title"] for row in screen["pressing"]] == ["Book travel insurance for Noosa"]
    far = _trip(client, client_id="trip-2", title="Japan", starts=(TODAY + timedelta(days=90)).isoformat(),
                ends=(TODAY + timedelta(days=104)).isoformat())
    assert far["when"] == "7 Mar 2027"
    assert all("Japan" not in row["title"] for row in client.get("/api/v2/quarters").json()["pressing"])  # too far off yet


def test_packing_from_the_usual_list_and_the_stylist(db, client, monkeypatch, closet):  # noqa: F811
    _setup(db, monkeypatch)
    monkeypatch.setattr(outfits, "_room_on", lambda session: True)
    trip = _trip(client, climate="hot", starts=(TODAY + timedelta(days=2)).isoformat(), ends=(TODAY + timedelta(days=6)).isoformat())
    assert trip["outfit"]["basis"] == "climate" and trip["outfit"]["words"] == "Hot"
    names = {piece["name"] for piece in trip["outfit"]["pieces"]}
    assert "Tan shorts" in names and "Wool coat" not in names
    packed = client.post(f"/api/v2/quarters/trips/{trip['id']}/pack-usual").json()
    assert [item["title"] for item in packed["packing"]] == list(quarters.USUAL_PACKING)
    packed = client.post(f"/api/v2/quarters/trips/{trip['id']}/pack-outfit",
                         json={"item_ids": [piece["id"] for piece in trip["outfit"]["pieces"]]}).json()
    assert names <= {item["title"] for item in packed["packing"]}
    client.post(f"/api/v2/quarters/trips/{trip['id']}/pack-usual")  # nothing doubles up
    assert len(client.get("/api/v2/quarters").json()["trips"]["trips"][0]["packing"]) == len(quarters.USUAL_PACKING) + len(names)
    pressing = [row for row in client.get("/api/v2/quarters").json()["pressing"] if row["kind"] == "packing"]
    assert pressing[0]["title"] == "Pack for Noosa" and pressing[0]["when"].startswith("In 2 days")
    client.put("/api/v2/quarters/tripitems", json={"trip": "trip-1", "title": "Snorkel"})
    usual = client.post(f"/api/v2/quarters/trips/{trip['id']}/save-usual").json()["usual"]
    assert "Snorkel" in usual and client.get("/api/v2/quarters").json()["trips"]["usual"] == usual
    cold = _trip(client, client_id="trip-2", title="Falls Creek", climate="cold", wet=True)
    assert {"Wool coat", "Navy raincoat"} & {piece["name"] for piece in cold["outfit"]["pieces"]} and "Tan shorts" not in str(cold["outfit"])


def test_the_itinerary_becomes_ghost_blocks_he_confirms(db, client, monkeypatch):
    _setup(db, monkeypatch)
    _trip(client)
    item = client.put("/api/v2/quarters/tripitems", json={"client_id": "it-1", "trip": "trip-1", "kind": "itinerary",
                                                          "title": "Fly out", "on": START.isoformat(), "at_time": "07:15",
                                                          "end_time": "09:30", "ref": "QF 610"}).json()
    assert item["block"] == "proposed"
    block = db.exec(select(ProposedBlock)).one()
    assert block.title == "Fly out · Noosa" and block.tags == "trip" and block.status == "proposed"
    client.put("/api/v2/quarters/tripitems", json={"client_id": "it-1", "title": "Fly out", "on": START.isoformat(), "at_time": "08:00"})
    db.refresh(block)
    assert len(db.exec(select(ProposedBlock)).all()) == 1 and (block.end_at - block.start_at) == timedelta(hours=1)  # moved, not doubled
    client.put("/api/v2/quarters/tripitems", json={"trip": "trip-1", "kind": "itinerary", "title": "Beach day", "on": START.isoformat()})
    assert len(db.exec(select(ProposedBlock)).all()) == 1  # a day with no time stays in the itinerary only
    block.status = "approved"
    db.add(block)
    db.commit()
    client.put("/api/v2/quarters/tripitems", json={"client_id": "it-1", "title": "Fly out", "on": START.isoformat(), "at_time": "10:00"})
    db.refresh(block)
    assert block.status == "approved"  # once he's confirmed it, it's his
    second = client.put("/api/v2/quarters/tripitems", json={"trip": "trip-1", "kind": "itinerary", "title": "Dinner",
                                                            "on": START.isoformat(), "at_time": "19:00"}).json()
    client.delete("/api/v2/quarters/trips/trip-1")
    assert second["block"] == "proposed"
    assert db.exec(select(ProposedBlock).where(ProposedBlock.title == "Dinner · Noosa")).one().status == "rejected"  # a waiting block goes
    db.refresh(block)
    assert block.status == "approved"  # a confirmed one stays
    assert client.get("/api/v2/quarters").json()["trips"]["trips"] == []


def test_a_finished_trip_moves_to_past_and_hugo_knows_whats_left(db, client, monkeypatch):
    _setup(db, monkeypatch)
    _trip(client)
    _trip(client, client_id="trip-old", title="Hobart", starts=(TODAY - timedelta(days=40)).isoformat(),
          ends=(TODAY - timedelta(days=35)).isoformat())
    trips = client.get("/api/v2/quarters").json()["trips"]
    assert [row["title"] for row in trips["trips"]] == ["Noosa"] and [row["title"] for row in trips["past"]] == ["Hobart"]
    assert trips["past"][0]["outfit"] is None
    line = quarters.chat_context(db)
    assert "Trips: Noosa to Noosa Heads (in 20 days, still to book: Flights, Stay" in line and "Hobart" not in line


def test_the_words_for_when(db, client, monkeypatch):
    _setup(db, monkeypatch)
    day = lambda offset: (TODAY + timedelta(days=offset)).isoformat()  # noqa: E731
    cases = [(0, 0, "Today"), (0, 3, "Starts today"), (-2, 3, "On now"), (-2, 0, "Last day"), (1, 4, "Tomorrow")]
    for index, (start, end, words) in enumerate(cases):
        made = client.put("/api/v2/quarters/trips", json={"client_id": f"w{index}", "title": "Trip", "starts": day(start), "ends": day(end)}).json()
        assert made["when"] == words
