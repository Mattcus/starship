"""Habits and routines (Phase 1 slice F). Rules only (core principle 1): when each is due, whether it fits
the current part of the day, and its streak.

Every write is safe to repeat from the phone's offline queue: adds carry a client_id, and a tick is
"set this day to done / not done", keyed by the phone's own local date.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta, timezone

from sqlmodel import Session, select

from . import crew_life, day_context
from .models import Habit, HabitCheck, Routine, RoutineRun

CADENCE = re.compile(r"^(daily|weekdays|x_per_week:[1-7])$")
SLOTS = ("morning", "midday", "evening", "wind_down", "any")
# The part of the day (from the context engine) each habit slot belongs to.
SLOT_FOR_SEGMENT = {"morning": "morning", "work": "midday", "lunch": "midday", "day": "midday",
                    "after_work": "evening", "evening": "evening", "wind_down": "wind_down"}


def valid_cadence(cadence: str) -> bool:
    return bool(CADENCE.match(cadence or ""))


def _per_week(cadence: str) -> int:
    return int(cadence.split(":")[1]) if cadence.startswith("x_per_week:") else 0


def _week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


# ---------------------------------------------------------------- rules

def is_due(cadence: str, done: set[date], today: date) -> bool:
    """Still to do today?"""
    if today in done:
        return False
    if cadence == "weekdays":
        return today.weekday() < 5
    if per_week := _per_week(cadence):
        start = _week_start(today)
        return sum(1 for day in done if start <= day <= today) < per_week
    return True


def scheduled_today(cadence: str, done: set[date], today: date) -> bool:
    """On today's list: due, or already done today (so a tick doesn't vanish)."""
    return today in done or is_due(cadence, done, today)


def streak(cadence: str, done: set[date], today: date) -> int:
    """Days (or weeks, for x_per_week) in a row, counting today only once it's done."""
    if per_week := _per_week(cadence):
        week = _week_start(today)
        count = lambda start: sum(1 for day in done if start <= day < start + timedelta(days=7))  # noqa: E731
        if count(week) < per_week:
            week -= timedelta(days=7)
        run = 0
        while count(week) >= per_week:
            run += 1
            week -= timedelta(days=7)
        return run
    counts = (lambda day: day.weekday() < 5) if cadence == "weekdays" else (lambda day: True)

    def previous(day: date) -> date:
        day -= timedelta(days=1)
        while not counts(day):
            day -= timedelta(days=1)
        return day

    day = today if counts(today) else previous(today)
    if day not in done:
        day = previous(day)
    run = 0
    while day in done:
        run += 1
        day = previous(day)
    return run


def slot_now(session: Session, now: datetime | None = None) -> str | None:
    """Which habit slot the current part of the day belongs to. None while asleep or in quiet hours."""
    context = day_context.context(session, now or datetime.now(timezone.utc))
    if context["quiet"]:
        return None
    key = (context.get("segment") or {}).get("key", "")
    if key == "commute":
        local = (now or datetime.now(timezone.utc)).astimezone(day_context.zone_for(session))
        return "morning" if local.hour < 12 else "evening"
    return SLOT_FOR_SEGMENT.get(key)


def fits(time_segment: str, slot: str | None) -> bool:
    if slot is None:
        return False
    if time_segment == "any":
        return True
    # Evening habits still fit during wind-down; a wind-down routine waits for wind-down.
    return time_segment == slot or (time_segment == "evening" and slot == "wind_down")


# ---------------------------------------------------------------- shapes

def _done_days(session: Session, model, column, item_id: int, since: date) -> set[date]:
    return set(session.exec(select(model.done_on).where(column == item_id, model.done_on >= since)).all())


def _window(today: date) -> date:
    return today - timedelta(days=400)


def steps_of(routine: Routine) -> list[dict]:
    try:
        rows = json.loads(routine.steps or "[]")
    except ValueError:
        return []
    return [{"title": str(row.get("title", ""))[:160], "minutes": max(0, min(int(row.get("minutes") or 0), 240))}
            for row in rows if isinstance(row, dict) and str(row.get("title", "")).strip()]


def habit_json(session: Session, habit: Habit, today: date, slot: str | None = None) -> dict:
    done = _done_days(session, HabitCheck, HabitCheck.habit_id, habit.id, _window(today))
    return {"id": habit.id, "title": habit.title, "cadence": habit.cadence, "time_segment": habit.time_segment,
            "room": habit.room, "active": habit.active, "streak": streak(habit.cadence, done, today),
            "best_streak": habit.best_streak, "done_today": today in done, "due_today": is_due(habit.cadence, done, today),
            "scheduled_today": scheduled_today(habit.cadence, done, today), "fits_now": fits(habit.time_segment, slot),
            "week": [(today - timedelta(days=offset)) in done for offset in range(6, -1, -1)]}


def routine_json(session: Session, routine: Routine, today: date, slot: str | None = None) -> dict:
    done = _done_days(session, RoutineRun, RoutineRun.routine_id, routine.id, _window(today))
    steps = steps_of(routine)
    return {"id": routine.id, "title": routine.title, "cadence": routine.cadence, "time_segment": routine.time_segment,
            "room": routine.room, "active": routine.active, "steps": steps, "minutes": sum(step["minutes"] for step in steps),
            "streak": streak(routine.cadence, done, today), "best_streak": routine.best_streak,
            "done_today": today in done, "due_today": is_due(routine.cadence, done, today),
            "scheduled_today": scheduled_today(routine.cadence, done, today), "fits_now": fits(routine.time_segment, slot)}


def board(session: Session, now: datetime | None = None) -> dict:
    """Everything for the habits screen: every active habit and routine, and the current slot."""
    today = crew_life.local_today(session)
    slot = slot_now(session, now)
    habits = session.exec(select(Habit).where(Habit.active.is_(True)).order_by(Habit.position, Habit.id)).all()
    routines = session.exec(select(Routine).where(Routine.active.is_(True)).order_by(Routine.position, Routine.id)).all()
    return {"date": today.isoformat(), "slot": slot,
            "habits": [habit_json(session, habit, today, slot) for habit in habits],
            "routines": [routine_json(session, routine, today, slot) for routine in routines]}


def for_bridge(session: Session, now: datetime | None = None) -> dict:
    """What fits right now: habits on today's list for this part of the day, and the routine to run."""
    full = board(session, now)
    habits = [row for row in full["habits"] if row["scheduled_today"] and row["fits_now"]]
    later = sum(1 for row in full["habits"] if row["due_today"] and not row["fits_now"])
    routine = next((row for row in full["routines"] if row["due_today"] and row["fits_now"]), None)
    return {"slot": full["slot"], "habits": habits, "later_today": later, "routine": routine}


# ---------------------------------------------------------------- writes

def _check(value: str, allowed, message: str) -> str:
    if value not in allowed:
        raise ValueError(message)
    return value


def _apply(item, changes: dict) -> None:
    if "title" in changes and changes["title"] is not None:
        title = str(changes["title"]).strip()[:160]
        if not title:
            raise ValueError("A title is needed")
        item.title = title
    if changes.get("cadence") is not None:
        if not valid_cadence(changes["cadence"]):
            raise ValueError("Cadence must be daily, weekdays or x_per_week:1–7")
        item.cadence = changes["cadence"]
    if changes.get("time_segment") is not None:
        item.time_segment = _check(changes["time_segment"], SLOTS, "Time must be morning, midday, evening, wind_down or any")
    if changes.get("room") is not None:
        item.room = str(changes["room"])[:40]
    if changes.get("active") is not None:
        item.active = bool(changes["active"])
    if changes.get("position") is not None:
        item.position = int(changes["position"])
    item.updated_at = datetime.now(timezone.utc)


def add_habit(session: Session, title: str, cadence: str = "daily", time_segment: str = "any", room: str = "",
              client_id: str = "") -> Habit:
    if client_id:
        existing = session.exec(select(Habit).where(Habit.client_id == client_id)).first()
        if existing:
            return existing
    habit = Habit(title="new", client_id=client_id)
    _apply(habit, {"title": title, "cadence": cadence, "time_segment": time_segment, "room": room})
    session.add(habit)
    session.commit()
    session.refresh(habit)
    return habit


def edit_habit(session: Session, habit: Habit, changes: dict) -> Habit:
    _apply(habit, changes)
    session.add(habit)
    session.commit()
    session.refresh(habit)
    return habit


def set_habit_day(session: Session, habit: Habit, day: date, done: bool) -> Habit:
    existing = session.exec(select(HabitCheck).where(HabitCheck.habit_id == habit.id, HabitCheck.done_on == day)).all()
    if done and not existing:
        session.add(HabitCheck(habit_id=habit.id, done_on=day))
    if not done:
        for row in existing:
            session.delete(row)
    session.commit()
    _refresh_streak(session, habit, HabitCheck, HabitCheck.habit_id)
    return habit


def add_routine(session: Session, title: str, steps: list[dict], cadence: str = "daily", time_segment: str = "morning",
                room: str = "", client_id: str = "") -> Routine:
    if client_id:
        existing = session.exec(select(Routine).where(Routine.client_id == client_id)).first()
        if existing:
            return existing
    routine = Routine(title="new", client_id=client_id)
    _apply(routine, {"title": title, "cadence": cadence, "time_segment": time_segment, "room": room})
    routine.steps = _steps_text(steps)
    session.add(routine)
    session.commit()
    session.refresh(routine)
    return routine


def _steps_text(steps: list[dict]) -> str:
    clean = [{"title": str(step.get("title", "")).strip()[:160], "minutes": max(0, min(int(step.get("minutes") or 0), 240))}
             for step in steps[:40] if str(step.get("title", "")).strip()]
    return json.dumps(clean)


def edit_routine(session: Session, routine: Routine, changes: dict) -> Routine:
    _apply(routine, changes)
    if changes.get("steps") is not None:
        routine.steps = _steps_text(changes["steps"])
    session.add(routine)
    session.commit()
    session.refresh(routine)
    return routine


def set_routine_day(session: Session, routine: Routine, day: date, done: bool, minutes: int | None = None) -> Routine:
    existing = session.exec(select(RoutineRun).where(RoutineRun.routine_id == routine.id, RoutineRun.done_on == day)).all()
    if done and not existing:
        session.add(RoutineRun(routine_id=routine.id, done_on=day, minutes=minutes))
    if not done:
        for row in existing:
            session.delete(row)
    session.commit()
    _refresh_streak(session, routine, RoutineRun, RoutineRun.routine_id)
    return routine


def _refresh_streak(session: Session, item, model, column) -> None:
    today = crew_life.local_today(session)
    done = _done_days(session, model, column, item.id, _window(today))
    item.streak = streak(item.cadence, done, today)
    item.best_streak = max(item.best_streak, item.streak)
    item.last_done_on = max(done) if done else None
    item.updated_at = datetime.now(timezone.utc)
    session.add(item)
    session.commit()
    session.refresh(item)
