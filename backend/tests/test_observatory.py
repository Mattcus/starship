"""Phase 4 slice A: the Observatory's calm mode and check-ins (rules only)."""
import json
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app import day_context, observatory
from app.models import Room
from tests.test_wardrobe import client, db  # noqa: F401

MEL = ZoneInfo("Australia/Melbourne")


def at(hour, minute=0, day=7):
    return datetime(2026, 12, day, hour, minute, tzinfo=MEL).astimezone(timezone.utc)


def test_seed_opens_the_observatory_once(db):
    assert observatory.seed(db) is True
    room = db.get(Room, "observatory")
    assert (room.state, room.setup_status, json.loads(room.modules)) == ("on", "done", ["observatory"])
    assert observatory.seed(db) is False


def test_seed_leaves_a_room_marcus_switched_off(db):
    room = db.get(Room, "observatory")
    room.state = "off"
    db.commit()
    observatory.seed(db)
    assert db.get(Room, "observatory").state == "off"


def test_calm_lengths(db, monkeypatch):
    monkeypatch.setattr(day_context, "zone_for", lambda session: MEL)
    assert observatory.calm_until(db, "hour", at(14)) == at(15)
    assert observatory.calm_until(db, "tonight", at(20)) == at(7, day=8)
    assert observatory.calm_until(db, "tonight", at(2)) == at(7)  # after midnight: until this morning
    assert observatory.calm_until(db, "day", at(9)) == at(0, day=8)


def test_calm_starts_ends_and_replaces(db, monkeypatch):
    monkeypatch.setattr(day_context, "zone_for", lambda session: MEL)
    assert not observatory.is_calm(db, at(14))
    first = observatory.start_calm(db, "hour", client_id="c1", now=at(14))
    assert observatory.is_calm(db, at(14, 30)) and not observatory.is_calm(db, at(15, 1))
    assert observatory.start_calm(db, "hour", client_id="c1", now=at(14, 5)).id == first.id  # a resend
    observatory.start_calm(db, "day", now=at(14, 10))
    assert observatory.active_calm(db, at(16)).kind == "day"
    assert observatory.calm_json(db, at(16))["label"] == "Crew quiet until 12 am"
    observatory.end_calm(db, at(16))
    assert not observatory.is_calm(db, at(16, 1))


def test_low_energy_check_in_offers_a_low_energy_day(db, monkeypatch):
    monkeypatch.setattr(day_context, "zone_for", lambda session: MEL)
    now = at(9)
    row = observatory.add_checkin(db, mood=3, energy=2, client_id="k1", at=now)
    assert observatory.add_checkin(db, mood=3, energy=2, client_id="k1", at=now).id == row.id
    data = observatory.screen(db, now)
    assert data["today"]["energy_word"] == "Low" and data["suggest_low_energy"] is True
    day_context.set_override(db, now.astimezone(MEL).date(), "low_energy")
    assert observatory.screen(db, now)["suggest_low_energy"] is False
    observatory.add_checkin(db, mood=4, energy=4, at=now + timedelta(hours=1))
    data = observatory.screen(db, now + timedelta(hours=2))
    assert data["today"]["mood_word"] == "Good" and data["week"]["count"] == 2


def test_check_ins_must_be_one_to_five(db):
    for mood, energy in ((0, 3), (3, 6)):
        try:
            observatory.add_checkin(db, mood=mood, energy=energy)
            assert False
        except ValueError:
            pass


def test_api_round_trip_and_calm_hides_bubbles(client):
    data = client.post("/api/v2/observatory/checkins", json={"mood": 4, "energy": 3, "client_id": "x"}).json()
    assert data["today"]["mood"] == 4
    assert client.post("/api/v2/observatory/checkins", json={"mood": 9, "energy": 3}).status_code == 422
    assert client.post("/api/v2/observatory/calm", json={"kind": "forever"}).status_code == 422
    data = client.post("/api/v2/observatory/calm", json={"kind": "hour"}).json()
    assert data["calm"]["kind"] == "hour"
    carousel = client.get("/api/v2/carousel").json()
    assert carousel["calm"]["kind"] == "hour"
    assert all(room["note"] is None for room in carousel["rooms"])
    assert client.delete("/api/v2/observatory/calm").json()["calm"] is None
