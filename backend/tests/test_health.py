"""Phase 4 slice C: Apple Health daily totals on the ship."""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app import day_context, health
from app.models import HealthDay
from tests.test_wardrobe import client, db  # noqa: F401

MEL = ZoneInfo("Australia/Melbourne")
NOW = datetime(2026, 12, 7, 9, tzinfo=MEL).astimezone(timezone.utc)
TODAY = date(2026, 12, 7)


def test_days_upsert_and_check_ranges(db, monkeypatch):
    monkeypatch.setattr(day_context, "zone_for", lambda session: MEL)
    rows = [{"day": "2026-12-07", "kind": "sleep_minutes", "value": 340}, {"day": "2026-12-07", "kind": "steps", "value": 4000}]
    assert health.save_days(db, rows, now=NOW) == 2
    health.save_days(db, [{"day": "2026-12-07", "kind": "steps", "value": 9000}], now=NOW)  # the day's total grew
    assert health.value(db, TODAY, "steps") == 9000
    assert len(db.exec(__import__("sqlmodel").select(HealthDay)).all()) == 2
    assert health.poor_sleep(db, TODAY) and not health.poor_sleep(db, TODAY - timedelta(days=1))
    for bad in ({"day": "2026-12-07", "kind": "mood", "value": 1}, {"day": "2026-12-07", "kind": "resting_hr", "value": 400},
                {"day": "2027-02-01", "kind": "steps", "value": 1}):
        try:
            health.save_days(db, [bad], now=NOW)
            assert False, bad
        except ValueError:
            pass


def test_samples_never_cover_real_readings_and_can_be_cleared(db, monkeypatch):
    monkeypatch.setattr(day_context, "zone_for", lambda session: MEL)
    health.save_days(db, [{"day": "2026-12-07", "kind": "weight_kg", "value": 82.4}], now=NOW)
    health.save_days(db, [{"day": "2026-12-07", "kind": "weight_kg", "value": 70}, {"day": "2026-12-06", "kind": "steps", "value": 5000}],
                     source="sample", now=NOW)
    assert health.value(db, TODAY, "weight_kg") == 82.4
    assert health.clear_samples(db) == 1
    assert health.value(db, TODAY - timedelta(days=1), "steps") is None


def test_api_round_trip(client):
    today = datetime.now(MEL).date().isoformat()
    data = client.post("/api/v2/health/days", json={"days": [{"day": today, "kind": "sleep_minutes", "value": 450},
                                                             {"day": today, "kind": "weight_kg", "value": 81.2}]}).json()
    assert data["sleep_last_night"] == "7h 30m" and data["latest_weight_kg"] == 81.2 and not data["poor_sleep"]
    assert client.post("/api/v2/health/days", json={"days": [{"day": today, "kind": "nope", "value": 1}]}).status_code == 422
    assert client.get("/api/v2/observatory").json()["health"]["sleep"] == "7h 30m"
    data = client.post("/api/v2/health/days", json={"days": [{"day": today, "kind": "steps", "value": 1}], "source": "sample"}).json()
    assert data["has_samples"] is True
    assert client.delete("/api/v2/health/samples").json()["has_samples"] is False
