"""The evening wrap on the Bridge (catch-up slice B, design §6). Plain rules, no AI, never a notification.

From 7 pm: what got done today (the wins log's own rules, plus each habit kept today), tomorrow at a glance
(the kind of day, the first event, the top mission) and one wind-down line from the day's own wind-down time.
"Not tonight" hides it until tomorrow.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone

from sqlmodel import Session, select

from . import captains_log, day_context, quests, schedule
from .models import CalendarEvent, ChecklistHold, Habit, HabitCheck

FROM_HOUR = 19
SHOWN = 6  # done rows listed; the rest are counted
SKIP_ROLES = {"day_job", "reminder", "routine"}  # the day type already says it's a work day


def _key(day: date) -> str:
    return f"evening:{day.isoformat()}"


def _local(session: Session, now: datetime | None) -> datetime:
    return (now or datetime.now(timezone.utc)).astimezone(day_context.zone_for(session))


def hidden(session: Session, day: date) -> bool:
    hold = session.get(ChecklistHold, _key(day))
    return bool(hold and hold.later_until and hold.later_until > day)


def hide(session: Session, now: datetime | None = None) -> None:
    """"Not tonight": gone until tomorrow."""
    day = _local(session, now).date()
    hold = session.get(ChecklistHold, _key(day)) or ChecklistHold(key=_key(day))
    hold.later_until = day + timedelta(days=1)
    session.add(hold)
    session.commit()


def done_today(session: Session, day: date) -> list[dict]:
    rows = [{"title": win["title"], "detail": win.get("detail", ""), "symbol": win["symbol"], "kind": win["kind"]}
            for win in captains_log.collect(session, day, day)]
    kept = {row["title"] for row in rows}
    habits = {row.id: row for row in session.exec(select(Habit)).all()}
    for check in session.exec(select(HabitCheck).where(HabitCheck.done_on == day)).all():
        habit = habits.get(check.habit_id)
        title = f"Kept up {habit.title}" if habit else ""
        if habit and title not in kept:
            rows.append({"title": title, "detail": "", "symbol": "flame.fill", "kind": "habit"})
            kept.add(title)
    return rows


def _first_event(session: Session, info: day_context.Day) -> dict | None:
    for event in info.events:
        if event.all_day or info.classifier.role(event) in SKIP_ROLES:
            continue
        return {"title": event.title or "Event", "start_at": schedule.aware(event.start_at).isoformat(timespec="seconds")}
    return None


def tomorrow(session: Session, day: date) -> dict:
    zone = day_context.zone_for(session)
    info = day_context.Day(session, day, zone)
    board = quests.board(session, day)
    hero = board.get("hero")
    top = None
    if hero:
        top = {"title": hero.get("next_step") or hero["title"], "quest": hero["quest_title"], "mission_id": hero["mission_id"]}
    else:
        rows = quests.next_missions(session, day, limit=1)
        if rows:
            top = {"title": rows[0]["title"], "quest": rows[0]["quest"], "mission_id": rows[0]["mission_id"]}
    return {"date": day.isoformat(), "day_type": {"key": info.key, "label": day_context.DAY_TYPES.get(info.key, info.key)},
            "first_event": _first_event(session, info), "top": top}


def _clock(moment: datetime) -> str:
    return moment.strftime("%-I:%M %p").lower().replace(":00", "")


def wind_down_line(session: Session, local: datetime) -> str:
    info = day_context.Day(session, local.date(), local.tzinfo)
    wind = next((row for row in info.segments if row["key"] == "wind_down"), None)
    if wind is None:
        return "Ease off when you're ready. Tomorrow's sorted."
    start, end = wind["_start"], wind["_end"]
    if local < start:
        return f"Wind-down from {_clock(start)}. Lights out around {_clock(end)}."
    return f"It's wind-down time. Lights out around {_clock(end)}."


def wrap(session: Session, now: datetime | None = None) -> dict | None:
    """The card from 7 pm to midnight, or None (before 7 pm, or after "Not tonight")."""
    local = _local(session, now)
    if local.hour < FROM_HOUR:
        return None
    today = local.date()
    if hidden(session, today):
        return None
    done = done_today(session, today)
    return {"date": today.isoformat(), "done": done[:SHOWN], "done_count": len(done),
            "tomorrow": tomorrow(session, today + timedelta(days=1)), "wind_down": wind_down_line(session, local)}
