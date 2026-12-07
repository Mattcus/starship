"""The captain's log and the wins log (Phase 4, slice B). Plain rules, no AI.

- Log entries are typed, one line or longer. Removing one hides it; nothing is deleted.
- A gentle "What went well today?" shows in the Observatory in the evening when there's no entry for today.
  It is never a notification, shows at most once a day, and "Not today" hides it until tomorrow.
- Wins are collected from where they already happen (finished missions and quests, money in, freedom milestones,
  routines finished, habits kept up, saved outfits worn) plus the ones Marcus adds himself. Grouped by week.
"""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone

from sqlmodel import Session, select

from . import day_context
from .models import (FinancialProfile, Habit, HabitCheck, LogEntry, ObservatorySettings, Outfit, Project, ProjectTask,
                     ReceivedIncome, Routine, RoutineRun, WearLog, Win, Workout)

ROOM = "observatory"
WEEKS = 8
PROMPT_FROM_HOUR = 18
PROMPTS = ("What went well today?", "What's one thing you're glad you did today?", "What would you tell tomorrow's you?",
           "Who or what made today a bit better?", "What did you get done that nobody saw?")
HABIT_WIN_TIMES = 3  # a habit kept up at least this many times in a week is a win
DONE = {"done", "complete", "completed"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def settings(session: Session) -> ObservatorySettings:
    row = session.get(ObservatorySettings, 1)
    if row is None:
        row = ObservatorySettings(id=1)
        session.add(row)
        session.commit()
        session.refresh(row)
    return row


def _today(session: Session, now: datetime | None = None) -> date:
    return _aware(now or _now()).astimezone(day_context.zone_for(session)).date()


# ---------------------------------------------------------------- captain's log

def _text(value: str) -> str:
    text = (value or "").strip()
    if not text:
        raise ValueError("Write something first.")
    return text[:4000]


def add_entry(session: Session, text: str, day: date | None = None, client_id: str = "", now: datetime | None = None) -> LogEntry:
    text = _text(text)
    if client_id:
        seen = session.exec(select(LogEntry).where(LogEntry.client_id == client_id)).first()
        if seen:
            return seen
    row = LogEntry(text=text, day=day or _today(session, now), client_id=client_id, room=ROOM)
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def edit_entry(session: Session, row: LogEntry, text: str | None = None, archived: bool | None = None) -> LogEntry:
    if text is not None:
        row.text = _text(text)
    if archived is not None:
        row.archived = archived
    row.updated_at = _now()
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def entry_json(row: LogEntry) -> dict:
    return {"id": row.id, "text": row.text, "day": row.day.isoformat(), "created_at": _aware(row.created_at).isoformat()}


def entries(session: Session, limit: int = 60) -> list[LogEntry]:
    return list(session.exec(select(LogEntry).where(LogEntry.archived.is_(False))
                             .order_by(LogEntry.day.desc(), LogEntry.created_at.desc()).limit(limit)).all())


def prompt(session: Session, now: datetime | None = None) -> str | None:
    """The evening question, or None. Never required and never pushed."""
    now = _aware(now or _now())
    local = now.astimezone(day_context.zone_for(session))
    row = settings(session)
    today = local.date()
    if not row.log_prompt or local.hour < PROMPT_FROM_HOUR or row.log_prompt_hidden_on == today:
        return None
    written = session.exec(select(LogEntry).where(LogEntry.day == today, LogEntry.archived.is_(False))).first()
    return None if written else PROMPTS[today.toordinal() % len(PROMPTS)]


def hide_prompt(session: Session, now: datetime | None = None) -> None:
    row = settings(session)
    row.log_prompt_hidden_on, row.updated_at = _today(session, now), _now()
    session.add(row)
    session.commit()


# ---------------------------------------------------------------- wins

def add_win(session: Session, title: str, day: date | None = None, client_id: str = "", now: datetime | None = None) -> Win:
    title = (title or "").strip()
    if not title:
        raise ValueError("Name the win.")
    if client_id:
        seen = session.exec(select(Win).where(Win.client_id == client_id)).first()
        if seen:
            return seen
    row = Win(title=title[:200], day=day or _today(session, now), client_id=client_id, room=ROOM)
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def remove_win(session: Session, row: Win) -> None:
    row.archived = True
    session.add(row)
    session.commit()


def _money(cents: int) -> str:
    return f"${cents / 100:,.0f}" if cents % 100 == 0 else f"${cents / 100:,.2f}"


def _week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


def collect(session: Session, since: date, until: date) -> list[dict]:
    """Every win from `since` to `until` (Melbourne dates, inclusive), newest first. Each is {kind, title, day, symbol, id?}."""
    zone = day_context.zone_for(session)
    start = datetime.combine(since, time.min, zone).astimezone(timezone.utc)
    end = datetime.combine(until + timedelta(days=1), time.min, zone).astimezone(timezone.utc)

    def local_day(value: datetime) -> date:
        return _aware(value).astimezone(zone).date()

    wins: list[dict] = []
    projects = {row.id: row for row in session.exec(select(Project)).all()}
    for task in session.exec(select(ProjectTask).where(ProjectTask.status.in_(DONE), ProjectTask.updated_at >= start,
                                                       ProjectTask.updated_at < end)).all():
        quest = projects.get(task.project_id)
        wins.append({"kind": "mission", "title": f"Finished {task.title}", "detail": quest.title if quest else "",
                     "day": local_day(task.updated_at), "symbol": "checkmark.seal.fill"})
    for quest in projects.values():
        updated = _aware(quest.updated_at)
        if quest.status.strip().lower() in DONE and start <= updated < end:
            wins.append({"kind": "quest", "title": f"Completed the {quest.title} quest", "detail": "",
                         "day": local_day(updated), "symbol": "flag.checkered"})
    for paid in session.exec(select(ReceivedIncome).where(ReceivedIncome.received_on >= since, ReceivedIncome.received_on <= until)).all():
        quest = projects.get(paid.project_id)
        wins.append({"kind": "money", "title": f"Paid {_money(paid.amount_cents)}", "detail": quest.title if quest else "",
                     "day": paid.received_on, "symbol": "dollarsign.circle.fill"})
    profile = session.get(FinancialProfile, 1)
    if profile and profile.freedom_hits:
        try:
            hits = json.loads(profile.freedom_hits)
        except (TypeError, json.JSONDecodeError):
            hits = {}
        for mark, on in (hits.items() if isinstance(hits, dict) else []):
            try:
                day = date.fromisoformat(on)
            except (TypeError, ValueError):
                continue
            if since <= day <= until:
                wins.append({"kind": "freedom", "title": f"Reached {mark}% of the freedom target", "detail": "",
                             "day": day, "symbol": "bird.fill"})
    routines = {row.id: row for row in session.exec(select(Routine)).all()}
    for run in session.exec(select(RoutineRun).where(RoutineRun.done_on >= since, RoutineRun.done_on <= until)).all():
        routine = routines.get(run.routine_id)
        if routine:
            wins.append({"kind": "routine", "title": f"Finished {routine.title}", "detail": "", "day": run.done_on,
                         "symbol": "list.bullet.rectangle.fill"})
    habits = {row.id: row for row in session.exec(select(Habit)).all()}
    by_week: dict[tuple[int, date], list[date]] = defaultdict(list)
    for check in session.exec(select(HabitCheck).where(HabitCheck.done_on >= since, HabitCheck.done_on <= until)).all():
        by_week[(check.habit_id, _week_start(check.done_on))].append(check.done_on)
    for (habit_id, _), days in by_week.items():
        habit = habits.get(habit_id)
        if habit and len(days) >= HABIT_WIN_TIMES:
            wins.append({"kind": "habit", "title": f"Kept up {habit.title}", "detail": f"{len(days)} times this week",
                         "day": max(days), "symbol": "flame.fill"})
    outfits = {row.id: row for row in session.exec(select(Outfit)).all()}
    for worn in session.exec(select(WearLog).where(WearLog.source == "saved", WearLog.worn_on >= since.isoformat(),
                                                   WearLog.worn_on <= until.isoformat())).all():
        outfit = outfits.get(worn.outfit_id or 0)
        if outfit:
            wins.append({"kind": "outfit", "title": f"Wore {outfit.name}", "detail": "", "day": date.fromisoformat(worn.worn_on),
                         "symbol": "tshirt.fill"})
    for workout in session.exec(select(Workout).where(Workout.status == "done", Workout.archived.is_(False),
                                                      Workout.day >= since, Workout.day <= until)).all():
        wins.append({"kind": "workout", "title": f"Trained: {workout.name or 'workout'}",
                     "detail": f"{workout.minutes} min" if workout.minutes else "", "day": workout.day,
                     "symbol": "figure.strengthtraining.traditional"})
    for own in session.exec(select(Win).where(Win.archived.is_(False), Win.day >= since, Win.day <= until)).all():
        wins.append({"kind": "own", "id": own.id, "title": own.title, "detail": "", "day": own.day, "symbol": "star.fill"})
    wins.sort(key=lambda row: (row["day"], row["kind"] == "own"), reverse=True)
    return wins


def weeks(session: Session, now: datetime | None = None, count: int = WEEKS) -> list[dict]:
    """The wins log: the last `count` weeks (Monday to Sunday), this week first. Empty weeks are kept, with no wins."""
    today = _today(session, now)
    first = _week_start(today) - timedelta(weeks=count - 1)
    grouped: dict[date, list[dict]] = defaultdict(list)
    for win in collect(session, first, today):
        grouped[_week_start(win["day"])].append({**win, "day": win["day"].isoformat()})
    out = []
    for offset in range(count):
        start = _week_start(today) - timedelta(weeks=offset)
        label = "This week" if offset == 0 else "Last week" if offset == 1 else f"Week of {start.strftime('%-d %b')}"
        out.append({"start": start.isoformat(), "label": label, "wins": grouped.get(start, [])})
    return out


def this_week_count(session: Session, now: datetime | None = None) -> int:
    today = _today(session, now)
    return len(collect(session, _week_start(today), today))
