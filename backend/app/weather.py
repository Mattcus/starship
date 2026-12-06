"""Today's Melbourne weather (Phase 3, slice C). Rules only, no AI.

- The server fetches the forecast from Open-Meteo (free, no key) once each morning, and on demand at most once an
  hour, and keeps it in `weathercache`. Screens read the cache and never wait for the network.
- Only Melbourne's rough location is sent (set by STARSHIP_WEATHER_LAT / _LON), never anything about Marcus.
- What it gives: high, low, the chance of rain, wind, and the feels-like temperature at the morning and evening
  commute, plus the coldest feels-like while he's out. With no forecast it falls back to the last one and the
  season, and says so.
"""
from __future__ import annotations

import json
import logging
import os
from datetime import date, datetime, timedelta, timezone

import httpx
from sqlmodel import Session, select

from .day_context import zone_for
from .models import WeatherCache

log = logging.getLogger(__name__)

URL = "https://api.open-meteo.com/v1/forecast"
PLACE = "Melbourne"
MORNING = (7, 9)  # the morning commute, local hours [start, end)
EVENING = (17, 19)
OUT = (7, 19)  # roughly when he's out and about
REFRESH_EVERY = timedelta(hours=1)
_last_attempt: datetime | None = None

SEASONS = {12: "summer", 1: "summer", 2: "summer", 3: "autumn", 4: "autumn", 5: "autumn",
           6: "winter", 7: "winter", 8: "winter", 9: "spring", 10: "spring", 11: "spring"}

# WMO weather codes → plain words and an SF Symbol for the phone.
CODES = [
    ((0,), "Clear", "sun.max.fill"), ((1,), "Mostly clear", "sun.max.fill"), ((2,), "Partly cloudy", "cloud.sun.fill"),
    ((3,), "Cloudy", "cloud.fill"), ((45, 48), "Fog", "cloud.fog.fill"), ((51, 53, 55, 56, 57), "Drizzle", "cloud.drizzle.fill"),
    ((61, 63, 66), "Rain", "cloud.rain.fill"), ((65, 67), "Heavy rain", "cloud.heavyrain.fill"),
    ((71, 73, 75, 77, 85, 86), "Snow", "cloud.snow.fill"), ((80, 81), "Showers", "cloud.sun.rain.fill"),
    ((82,), "Heavy showers", "cloud.heavyrain.fill"), ((95, 96, 99), "Storms", "cloud.bolt.rain.fill"),
]


def describe(code: int | None) -> tuple[str, str]:
    for codes, label, symbol in CODES:
        if code in codes:
            return label, symbol
    return "Unknown", "cloud.fill"


def season_for(day: date) -> str:
    return SEASONS[day.month]


def _location() -> tuple[float, float]:
    try:
        return round(float(os.getenv("STARSHIP_WEATHER_LAT", "-37.81")), 2), round(float(os.getenv("STARSHIP_WEATHER_LON", "144.96")), 2)
    except ValueError:
        return -37.81, 144.96


# ---------------------------------------------------------------- reading a forecast

def _window(hours: list[dict], window: tuple[int, int]) -> list[dict]:
    return [hour for hour in hours if window[0] <= int(hour["time"][11:13]) < window[1]]


def _min(values) -> float | None:
    values = [value for value in values if value is not None]
    return round(min(values)) if values else None


def _max(values) -> float | None:
    values = [value for value in values if value is not None]
    return round(max(values)) if values else None


def summarise(day: str, hours: list[dict], daily: dict) -> dict:
    """The words and numbers a screen or the outfit engine needs for one day."""
    label, symbol = describe(daily.get("code"))
    out = _window(hours, OUT)
    return {
        "date": day, "label": label, "symbol": symbol,
        "high": _max([daily.get("high")]), "low": _min([daily.get("low")]),
        "rain_chance": _max([daily.get("rain_chance")]) or 0, "rain_mm": round(daily.get("rain_mm") or 0, 1),
        "wind_kmh": _max([daily.get("wind_kmh")]),
        "feels_morning": _min(hour["feels"] for hour in _window(hours, MORNING)),
        "feels_evening": _min(hour["feels"] for hour in _window(hours, EVENING)),
        "coldest_out": _min(hour["feels"] for hour in out),
        "warmest_out": _max(hour["feels"] for hour in out),
        "rain_out": _max(hour["rain_chance"] for hour in out) or 0,
    }


def parse(payload: dict) -> dict[str, tuple[dict, list[dict]]]:
    """Open-Meteo's answer → {date: (summary, hours)}."""
    hourly, daily = payload.get("hourly") or {}, payload.get("daily") or {}
    times = hourly.get("time") or []

    def column(block: dict, key: str, index: int):
        values = block.get(key) or []
        return values[index] if index < len(values) else None

    hours = [{"time": stamp, "temp": column(hourly, "temperature_2m", i), "feels": column(hourly, "apparent_temperature", i),
              "rain_chance": column(hourly, "precipitation_probability", i), "wind": column(hourly, "wind_speed_10m", i),
              "code": column(hourly, "weather_code", i)} for i, stamp in enumerate(times)]
    days = {}
    for i, day in enumerate(daily.get("time") or []):
        facts = {"code": column(daily, "weather_code", i), "high": column(daily, "temperature_2m_max", i),
                 "low": column(daily, "temperature_2m_min", i), "rain_chance": column(daily, "precipitation_probability_max", i),
                 "rain_mm": column(daily, "precipitation_sum", i), "wind_kmh": column(daily, "wind_speed_10m_max", i)}
        own = [hour for hour in hours if hour["time"].startswith(day)]
        days[day] = (summarise(day, own, facts), own)
    return days


# ---------------------------------------------------------------- fetching

async def fetch(session: Session) -> bool:
    """Fetch today's and tomorrow's forecast and keep it. False if the network or the answer let us down."""
    global _last_attempt
    if not enabled():
        return False
    _last_attempt = datetime.now(timezone.utc)
    lat, lon = _location()
    params = {
        "latitude": lat, "longitude": lon, "timezone": str(zone_for(session)), "forecast_days": 2,
        "hourly": "temperature_2m,apparent_temperature,precipitation_probability,wind_speed_10m,weather_code",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,precipitation_sum,wind_speed_10m_max",
    }
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(15.0, connect=5.0)) as client:
            response = await client.get(URL, params=params)
            response.raise_for_status()
        days = parse(response.json())
    except Exception as exc:
        log.info("Weather fetch failed (%s)", type(exc).__name__)
        return False
    if not days:
        return False
    fetched = datetime.now(timezone.utc)
    for day, (summary, hours) in days.items():
        row = session.exec(select(WeatherCache).where(WeatherCache.forecast_date == day)).first() or WeatherCache(forecast_date=day)
        row.summary, row.hourly, row.fetched_at = json.dumps(summary), json.dumps(hours), fetched
        session.add(row)
    session.commit()
    return True


def _aware(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def enabled() -> bool:
    return os.getenv("STARSHIP_WEATHER", "on").strip().lower() != "off"


def needs_refresh(session: Session, now: datetime | None = None) -> bool:
    """True when today's forecast is missing or over an hour old, and we haven't tried in the last hour."""
    if not enabled():
        return False
    now = now or datetime.now(timezone.utc)
    if _last_attempt and now - _last_attempt < REFRESH_EVERY:
        return False
    today = now.astimezone(zone_for(session)).date().isoformat()
    row = session.exec(select(WeatherCache).where(WeatherCache.forecast_date == today)).first()
    return row is None or now - _aware(row.fetched_at) >= REFRESH_EVERY


async def morning_job() -> None:
    from .db import engine
    with Session(engine) as session:
        if await fetch(session):
            log.info("Weather fetched for the day")


async def refresh_job() -> None:
    """On demand from a screen: at most once an hour."""
    from .db import engine
    with Session(engine) as session:
        if needs_refresh(session):
            await fetch(session)


# ---------------------------------------------------------------- what screens read

def _row(session: Session, day: str) -> WeatherCache | None:
    return session.exec(select(WeatherCache).where(WeatherCache.forecast_date == day)).first()


def forecast(session: Session, now: datetime | None = None) -> dict:
    """Today's weather from the cache, with tomorrow's, the season, and whether it's out of date."""
    now = now or datetime.now(timezone.utc)
    today = now.astimezone(zone_for(session)).date()
    tomorrow = today + timedelta(days=1)
    row, next_row = _row(session, today.isoformat()), _row(session, tomorrow.isoformat())
    stale = False
    if row is None:
        # The last forecast we have, if it's recent enough to be better than nothing.
        row = session.exec(select(WeatherCache).where(WeatherCache.forecast_date < today.isoformat(),
                                                      WeatherCache.forecast_date >= (today - timedelta(days=3)).isoformat())
                           .order_by(WeatherCache.forecast_date.desc())).first()
        stale = row is not None
    summary = json.loads(row.summary) if row else None
    note = ""
    if row is None:
        note = f"No forecast yet. Going by the season ({season_for(today)})."
    elif stale:
        note = f"No forecast for today yet. Using {summary['date']}'s."
    elif now - _aware(row.fetched_at) > timedelta(hours=12):
        note = "This forecast is more than 12 hours old."
    return {
        "place": PLACE, "date": today.isoformat(), "season": season_for(today), "available": row is not None,
        "stale": stale, "fetched_at": _aware(row.fetched_at).isoformat() if row else None, "note": note,
        "today": summary, "tomorrow": json.loads(next_row.summary) if next_row else None,
        "hourly": json.loads(row.hourly) if row and not stale else [],
    }


def line(summary: dict | None) -> str:
    """One plain line: "Showers, 9–17°, 60% rain, feels 6° at 8am"."""
    if not summary:
        return ""
    parts = [summary["label"]]
    if summary.get("low") is not None and summary.get("high") is not None:
        parts.append(f"{summary['low']}–{summary['high']}°")
    if summary.get("rain_chance"):
        parts.append(f"{summary['rain_chance']}% rain")
    if summary.get("feels_morning") is not None:
        parts.append(f"feels {summary['feels_morning']}° this morning")
    return ", ".join(parts)
