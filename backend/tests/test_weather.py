"""Melbourne weather (Phase 3, slice C): fetched by the server, cached, and read by screens without waiting."""
import asyncio
import json
from datetime import datetime, timezone

import httpx
import pytest

from app import weather
from app.models import WeatherCache
from tests.test_wardrobe import client, db  # noqa: F401  (shared fixtures)

NOW = datetime(2026, 12, 6, 20, 0, tzinfo=timezone.utc)  # 7am on the 7th in Melbourne


def reply(day="2026-12-07", next_day="2026-12-08"):
    hours = [f"{d}T{h:02d}:00" for d in (day, next_day) for h in range(24)]
    feels = [10 + (h % 24) * 0.5 for h in range(48)]  # 7am feels 13.5, 5pm 18.5
    return {
        "hourly": {"time": hours, "temperature_2m": [f + 2 for f in feels], "apparent_temperature": feels,
                   "precipitation_probability": [70 if 8 <= h % 24 < 10 else 10 for h in range(48)],
                   "wind_speed_10m": [15] * 48, "weather_code": [61] * 48},
        "daily": {"time": [day, next_day], "weather_code": [80, 3], "temperature_2m_max": [21.4, 25.0],
                  "temperature_2m_min": [11.6, 13.0], "precipitation_probability_max": [70, 5],
                  "precipitation_sum": [3.24, 0], "wind_speed_10m_max": [28.3, 12]},
    }


@pytest.fixture
def online(monkeypatch):
    monkeypatch.setenv("STARSHIP_WEATHER", "on")
    monkeypatch.setattr(weather, "_last_attempt", None)
    sent = {}

    def handler(request):
        sent["params"] = dict(request.url.params)
        return httpx.Response(200, json=reply())
    real = httpx.AsyncClient
    monkeypatch.setattr(weather.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    return sent


def test_the_forecast_is_summed_up_for_the_day():
    days = weather.parse(reply())
    today, hours = days["2026-12-07"]
    assert len(hours) == 24
    assert (today["label"], today["symbol"], today["high"], today["low"]) == ("Showers", "cloud.sun.rain.fill", 21, 12)
    assert (today["feels_morning"], today["feels_evening"], today["coldest_out"]) == (14, 18, 14)
    assert (today["rain_chance"], today["rain_out"], today["rain_mm"], today["wind_kmh"]) == (70, 70, 3.2, 28)
    assert weather.line(today) == "Showers, 12–21°, 70% rain, feels 14° this morning"


def test_only_melbournes_rough_location_is_sent(db, online):
    assert asyncio.run(weather.fetch(db)) is True
    params = online["params"]
    assert (params["latitude"], params["longitude"], params["timezone"]) == ("-37.81", "144.96", "Australia/Melbourne")
    assert set(params) == {"latitude", "longitude", "timezone", "forecast_days", "hourly", "daily"}


def test_fetching_twice_keeps_one_row_per_day(db, online):
    asyncio.run(weather.fetch(db))
    asyncio.run(weather.fetch(db))
    assert sorted(row.forecast_date for row in db.exec(weather.select(WeatherCache)).all()) == ["2026-12-07", "2026-12-08"]


def test_screens_read_the_cache(db, online):
    asyncio.run(weather.fetch(db))
    found = weather.forecast(db, now=NOW)
    assert found["available"] and not found["stale"] and found["note"] == ""
    assert found["today"]["high"] == 21 and found["tomorrow"]["high"] == 25 and len(found["hourly"]) == 24
    assert found["season"] == "summer"


def test_no_forecast_falls_back_to_the_last_one_then_the_season(db):
    empty = weather.forecast(db, now=NOW)
    assert (empty["available"], empty["today"]) == (False, None)
    assert empty["note"] == "No forecast yet. Going by the season (summer)."
    summary, hours = weather.parse(reply(day="2026-12-06", next_day="2026-12-07"))["2026-12-06"]
    db.add(WeatherCache(forecast_date="2026-12-06", summary=json.dumps(summary), hourly=json.dumps(hours)))
    db.commit()
    later = weather.forecast(db, now=datetime(2026, 12, 7, 20, 0, tzinfo=timezone.utc))  # the 8th: nothing for today
    assert later["stale"] and later["today"]["date"] == "2026-12-06" and later["hourly"] == []
    assert later["note"] == "No forecast for today yet. Using 2026-12-06's."


def test_a_failed_fetch_changes_nothing_and_waits_an_hour(db, monkeypatch):
    monkeypatch.setenv("STARSHIP_WEATHER", "on")
    monkeypatch.setattr(weather, "_last_attempt", None)
    real = httpx.AsyncClient
    monkeypatch.setattr(weather.httpx, "AsyncClient",
                        lambda **kw: real(transport=httpx.MockTransport(lambda r: httpx.Response(503)), **kw))
    assert asyncio.run(weather.fetch(db)) is False
    assert db.exec(weather.select(WeatherCache)).all() == []
    assert weather.needs_refresh(db) is False  # tried just now


def test_refreshes_at_most_hourly(db, online, monkeypatch):
    assert weather.needs_refresh(db)
    asyncio.run(weather.fetch(db))
    monkeypatch.setattr(weather, "_last_attempt", None)
    later = datetime.now(timezone.utc)
    # Fetched just now covers today only if today is a day in the reply; give it today's date to be sure.
    for row in db.exec(weather.select(WeatherCache)).all():
        row.forecast_date = later.astimezone(weather.zone_for(db)).date().isoformat() if row.forecast_date == "2026-12-07" else "x"
    db.commit()
    assert not weather.needs_refresh(db, now=later)


def test_switched_off_means_no_network(db, monkeypatch):
    monkeypatch.setenv("STARSHIP_WEATHER", "off")
    assert asyncio.run(weather.fetch(db)) is False and weather.needs_refresh(db) is False


def test_the_api_and_the_wardrobe_show_it(client, db, online):
    asyncio.run(weather.fetch(db))
    body = client.get("/api/v2/weather").json()
    assert body["place"] == "Melbourne" and "today" in body
    wardrobe_screen = client.get("/api/v2/wardrobe").json()
    assert wardrobe_screen["weather"]["place"] == "Melbourne" and wardrobe_screen["weather"]["hourly"] == []


def test_weather_needs_a_paired_phone(client):
    client.headers.pop("Authorization")
    assert client.get("/api/v2/weather").status_code == 401
