"""The Observatory (Phase 4, slice A): calm mode and mood/energy check-ins. Plain rules, no AI.

- Calm mode quiets the whole crew for an hour, tonight (until 7am) or all day (until midnight). While it's on the
  scheduler makes no crew check-ins and pushes nothing from the crew; Marcus's own reminders still go out, and a
  reply to a message he sent himself still comes. The carousel hides the crew's speech bubbles.
- A check-in is mood and energy, 1–5 each. Energy of 2 or less offers "low energy" for today (one tap on the phone;
  the day type is never changed for him).
- Breathing exercises live on the phone (they must work with no signal).
"""
from __future__ import annotations

import json
from datetime import datetime, time, timedelta, timezone

from sqlmodel import Session, select

from . import day_context
from .models import CalmPeriod, CheckIn, Room

ROOM = "observatory"
CALM_KINDS = {"hour": "For an hour", "tonight": "Tonight", "day": "All day"}
LOW_ENERGY = 2
MOOD_WORDS = {1: "Rough", 2: "Low", 3: "Okay", 4: "Good", 5: "Great"}
ENERGY_WORDS = {1: "Empty", 2: "Low", 3: "Steady", 4: "Good", 5: "Full"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _iso(value: datetime | None) -> str | None:
    return _aware(value).isoformat() if value else None


def seed(session: Session) -> bool:
    """Open the Observatory the first time, the same way the Wardrobe opened (D17). A room Marcus switched off stays off."""
    room = session.get(Room, ROOM)
    if room is None or room.setup_status != "not_started" or json.loads(room.modules or "[]") != ["setup"]:
        return False
    room.modules, room.setup_status, room.updated_at = json.dumps(["observatory"]), "done", _now()
    if room.state == "dimmed":
        room.state = "on"
    session.add(room)
    session.commit()
    return True


# ---------------------------------------------------------------- calm mode

def calm_until(session: Session, kind: str, now: datetime | None = None) -> datetime:
    now = _aware(now or _now())
    zone = day_context.zone_for(session)
    local = now.astimezone(zone)
    if kind == "hour":
        return now + timedelta(hours=1)
    if kind == "tonight":
        morning = datetime.combine(local.date() + timedelta(days=1 if local.hour >= 7 else 0), time(7), zone)
        return morning.astimezone(timezone.utc)
    if kind == "day":
        return datetime.combine(local.date() + timedelta(days=1), time(0), zone).astimezone(timezone.utc)
    raise ValueError("Pick an hour, tonight or all day.")


def active_calm(session: Session, now: datetime | None = None) -> CalmPeriod | None:
    now = _aware(now or _now())
    rows = session.exec(select(CalmPeriod).where(CalmPeriod.ended_at.is_(None)).order_by(CalmPeriod.until.desc())).all()
    return next((row for row in rows if _aware(row.until) > now and _aware(row.started_at) <= now), None)


def is_calm(session: Session, now: datetime | None = None) -> bool:
    """Calm mode, or a confirmed evening off or rest day (slice B), covers now."""
    try:
        from . import week_load
        return active_calm(session, now) is not None or week_load.resting_now(session, now) is not None
    except Exception:  # calm must never stop the scheduler or a screen
        return False


def start_calm(session: Session, kind: str, client_id: str = "", now: datetime | None = None) -> CalmPeriod:
    now = _aware(now or _now())
    if client_id:
        seen = session.exec(select(CalmPeriod).where(CalmPeriod.client_id == client_id)).first()
        if seen:
            return seen
    until = calm_until(session, kind, now)
    current = active_calm(session, now)
    if current:  # a new choice replaces the running one
        current.ended_at = now
        session.add(current)
    period = CalmPeriod(kind=kind, started_at=now, until=until, client_id=client_id)
    session.add(period)
    session.commit()
    session.refresh(period)
    return period


def end_calm(session: Session, now: datetime | None = None) -> None:
    now = _aware(now or _now())
    current = active_calm(session, now)
    if current:
        current.ended_at = now
        session.add(current)
        session.commit()


def _clock(session: Session, value: datetime) -> str:
    return _aware(value).astimezone(day_context.zone_for(session)).strftime("%-I:%M %p").lower().replace(":00", "")


def calm_json(session: Session, now: datetime | None = None) -> dict | None:
    """Calm mode if it's on, else a confirmed rest block covering now (which ends by itself: no "End now")."""
    period = active_calm(session, now)
    if period is not None:
        return {"kind": period.kind, "until": _iso(period.until), "label": f"Crew quiet until {_clock(session, period.until)}",
                "can_end": True}
    from . import week_load
    rest = week_load.resting_now(session, now)
    if rest is not None:
        return {"kind": "rest", "until": _iso(rest.end_at), "label": f"{rest.title}: crew quiet until {_clock(session, rest.end_at)}",
                "can_end": False}
    return None


# ---------------------------------------------------------------- check-ins

def _check_scale(value, name: str) -> int:
    if not isinstance(value, int) or not 1 <= value <= 5:
        raise ValueError(f"{name} must be 1 to 5.")
    return value


def add_checkin(session: Session, mood: int, energy: int, note: str = "", client_id: str = "",
                at: datetime | None = None) -> CheckIn:
    mood, energy = _check_scale(mood, "Mood"), _check_scale(energy, "Energy")
    if client_id:
        seen = session.exec(select(CheckIn).where(CheckIn.client_id == client_id)).first()
        if seen:
            return seen
    row = CheckIn(mood=mood, energy=energy, note=note.strip()[:500], client_id=client_id, room=ROOM,
                  created_at=_aware(at) if at else _now())
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def checkin_json(row: CheckIn) -> dict:
    return {"id": row.id, "mood": row.mood, "energy": row.energy, "note": row.note,
            "mood_word": MOOD_WORDS[row.mood], "energy_word": ENERGY_WORDS[row.energy], "created_at": _iso(row.created_at)}


def suggest_low_energy(session: Session, row: CheckIn | None, now: datetime | None = None) -> bool:
    """Offer "low energy" for today after a low check-in today, unless today is already low energy, sick or off."""
    if row is None or row.energy > LOW_ENERGY:
        return False
    zone = day_context.zone_for(session)
    today = (now or _now()).astimezone(zone).date()
    if _aware(row.created_at).astimezone(zone).date() != today:
        return False
    saved = day_context.override_for(session, today)
    return not (saved and saved.day_type in {"low_energy", "sick", "day_off"})


def recent_checkins(session: Session, days: int = 14, now: datetime | None = None) -> list[CheckIn]:
    since = _aware(now or _now()) - timedelta(days=days)
    return list(session.exec(select(CheckIn).where(CheckIn.created_at >= since).order_by(CheckIn.created_at.desc())).all())


# ---------------------------------------------------------------- screen

def _health(session: Session, today) -> dict | None:
    """Last night's sleep and resting heart rate from Apple Health (slice C), if the phone has sent them."""
    from . import health
    sleep, heart = health.value(session, today, "sleep_minutes"), health.value(session, today, "resting_hr")
    if sleep is None and heart is None:
        return None
    return {"sleep_minutes": sleep, "sleep": health._hours(sleep) if sleep is not None else None,
            "resting_hr": round(heart) if heart is not None else None, "poor_sleep": health.poor_sleep(session, today)}


def _today_checkin(session: Session, now: datetime) -> CheckIn | None:
    zone = day_context.zone_for(session)
    today = now.astimezone(zone).date()
    latest = session.exec(select(CheckIn).order_by(CheckIn.created_at.desc())).first()
    return latest if latest and _aware(latest.created_at).astimezone(zone).date() == today else None


def screen(session: Session, now: datetime | None = None) -> dict:
    from . import captains_log, week_load
    now = _aware(now or _now())
    zone = day_context.zone_for(session)
    today = now.astimezone(zone).date()
    recent = recent_checkins(session, now=now)
    todays = [row for row in recent if _aware(row.created_at).astimezone(zone).date() == today]
    latest = todays[0] if todays else None
    week = [row for row in recent if _aware(row.created_at) >= now - timedelta(days=7)]
    average = ({"mood": round(sum(r.mood for r in week) / len(week), 1), "energy": round(sum(r.energy for r in week) / len(week), 1),
                "count": len(week)} if week else None)
    return {
        "date": today.isoformat(),
        "calm": calm_json(session, now),
        "calm_options": [{"key": key, "label": label} for key, label in CALM_KINDS.items()],
        "today": checkin_json(latest) if latest else None,
        "suggest_low_energy": suggest_low_energy(session, latest, now),
        "recent": [checkin_json(row) for row in recent[:30]],
        "week": average,
        "mood_words": {str(k): v for k, v in MOOD_WORDS.items()},
        "energy_words": {str(k): v for k, v in ENERGY_WORDS.items()},
        "log": [captains_log.entry_json(row) for row in captains_log.entries(session)],
        "log_prompt": captains_log.prompt(session, now),
        "wins": captains_log.weeks(session, now),
        "load": week_load.week(session, now),
        "rest_options": [{"key": key, "label": label} for key, (label, _, _) in week_load.REST_KINDS.items()],
        "winddown": week_load.winddown_json(session),
        "health": _health(session, today),
        "generated_at": now.isoformat(),
    }


def glance(session: Session) -> dict:
    """The carousel's line for the Observatory."""
    now = _now()
    calm = calm_json(session, now)
    row = _today_checkin(session, now)
    today = checkin_json(row) if row else None
    highlights = []
    if today:
        highlights = [{"label": "Mood", "value": today["mood_word"], "symbol": "face.smiling", "progress": today["mood"] * 20, "cents": None},
                      {"label": "Energy", "value": today["energy_word"], "symbol": "bolt.fill", "progress": today["energy"] * 20, "cents": None}]
    if calm:
        rest = calm["kind"] == "rest"
        title, _, quiet = calm["label"].partition(": ") if rest else ("Calm", "", calm["label"])
        return {"line": calm["label"], "detail": "Rest time" if rest else "Calm mode is on", "badge": 0,
                "highlights": [{"label": title, "value": quiet, "symbol": "moon.zzz.fill" if rest else "moon.fill",
                                "progress": None, "cents": None}] + highlights}
    if today:
        return {"line": f"Feeling {today['mood_word'].lower()}", "detail": f"Energy {today['energy_word'].lower()}", "badge": 0,
                "highlights": highlights}
    return {"line": "How are you going?", "detail": "Check in, breathe, or quiet the crew", "badge": 0, "highlights": []}
