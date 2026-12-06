"""The Apple Health bridge on the ship (Phase 4, slice C). Plain rules, no AI.

The phone reads Apple Health (with Marcus's permission) and sends daily totals: one row per day per kind. Raw samples
never leave the phone. The Kitchen, Gym and Bridge read these rows, so their screens still load from the ship and cache.
A resend replaces that day's value. Sample data from the simulator is marked `sample` and can be cleared.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlmodel import Session, select

from . import day_context
from .models import HealthDay

# kind -> (label, unit, lowest, highest). Values outside the range are refused as a misread.
KINDS = {
    "sleep_minutes": ("Sleep", "min", 0, 24 * 60),
    "resting_hr": ("Resting heart rate", "bpm", 20, 220),
    "active_kj": ("Active energy", "kJ", 0, 40000),
    "steps": ("Steps", "steps", 0, 150000),
    "weight_kg": ("Weight", "kg", 20, 400),
    "dietary_kj": ("Food energy", "kJ", 0, 60000),
    "workout_minutes": ("Workouts", "min", 0, 24 * 60),
    "workout_kj": ("Burnt in workouts", "kJ", 0, 40000),
    "workouts": ("Workouts", "count", 0, 30),
}
SOURCES = {"health", "sample"}
POOR_SLEEP_MINUTES = 6 * 60
KEEP_DAYS = 60  # what the phone sends at most in one go


def _now() -> datetime:
    return datetime.now(timezone.utc)


def save_days(session: Session, rows: list[dict], source: str = "health", now: datetime | None = None) -> int:
    """Upsert daily totals. Each row is {day, kind, value}. Returns how many were saved. Bad rows raise ValueError."""
    if source not in SOURCES:
        raise ValueError("Unknown source.")
    today = (now or _now()).astimezone(day_context.zone_for(session)).date()
    clean = []
    for row in rows:
        kind = row.get("kind")
        if kind not in KINDS:
            raise ValueError(f"Unknown kind: {kind}.")
        day = row.get("day")
        day = date.fromisoformat(day) if isinstance(day, str) else day
        if not isinstance(day, date) or day > today + timedelta(days=1) or day < today - timedelta(days=KEEP_DAYS * 6):
            raise ValueError("That day doesn't look right.")
        value = float(row.get("value"))
        _, _, low, high = KINDS[kind]
        if not low <= value <= high:
            raise ValueError(f"{KINDS[kind][0]} of {value:g} doesn't look right.")
        clean.append((day, kind, value))
    existing = {}
    if clean:
        days = {day for day, _, _ in clean}
        for row in session.exec(select(HealthDay).where(HealthDay.day.in_(days))).all():
            existing[(row.day, row.kind)] = row
    for day, kind, value in clean:
        row = existing.get((day, kind))
        if row is None:
            row = HealthDay(day=day, kind=kind)
            existing[(day, kind)] = row
        elif row.source == "health" and source == "sample":
            continue  # sample data never covers real readings
        row.value, row.source, row.updated_at = value, source, _now()
        session.add(row)
    session.commit()
    return len(clean)


def clear_samples(session: Session) -> int:
    rows = session.exec(select(HealthDay).where(HealthDay.source == "sample")).all()
    for row in rows:
        session.delete(row)  # only simulator sample data is ever deleted
    session.commit()
    return len(rows)


def value(session: Session, day: date, kind: str) -> float | None:
    row = session.exec(select(HealthDay).where(HealthDay.day == day, HealthDay.kind == kind)).first()
    return row.value if row else None


def latest(session: Session, kind: str, on_or_before: date | None = None) -> HealthDay | None:
    query = select(HealthDay).where(HealthDay.kind == kind)
    if on_or_before:
        query = query.where(HealthDay.day <= on_or_before)
    return session.exec(query.order_by(HealthDay.day.desc())).first()


def poor_sleep(session: Session, day: date) -> bool:
    """Last night's sleep (stored on the morning's date) was under 6 hours. No reading means not poor."""
    minutes = value(session, day, "sleep_minutes")
    return minutes is not None and minutes < POOR_SLEEP_MINUTES


def _hours(minutes: float) -> str:
    return f"{int(minutes // 60)}h {int(minutes % 60):02d}m"


def summary(session: Session, days: int = 14, now: datetime | None = None) -> dict:
    today = (now or _now()).astimezone(day_context.zone_for(session)).date()
    first = today - timedelta(days=days - 1)
    rows = session.exec(select(HealthDay).where(HealthDay.day >= first, HealthDay.day <= today)).all()
    by_day: dict[date, dict] = {}
    for row in rows:
        by_day.setdefault(row.day, {})[row.kind] = row.value
    weight = latest(session, "weight_kg", today)
    last_sync = max((row.updated_at for row in rows), default=None)
    sleep = by_day.get(today, {}).get("sleep_minutes")
    return {
        "today": today.isoformat(),
        "days": [{"day": (first + timedelta(days=i)).isoformat(), **by_day.get(first + timedelta(days=i), {})} for i in range(days)],
        "latest_weight_kg": weight.value if weight else None,
        "latest_weight_on": weight.day.isoformat() if weight else None,
        "sleep_last_night": _hours(sleep) if sleep is not None else None,
        "poor_sleep": poor_sleep(session, today),
        "has_data": bool(rows),
        "has_samples": any(row.source == "sample" for row in rows),
        "last_sync_at": (last_sync if last_sync.tzinfo else last_sync.replace(tzinfo=timezone.utc)).isoformat() if last_sync else None,
        "kinds": {kind: {"label": label, "unit": unit} for kind, (label, unit, _, _) in KINDS.items()},
    }
