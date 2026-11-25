"""Suggestions worth a decision, each checked against the free time Marcus actually has.

- A quest that isn't active has a deadline coming: suggest making it active, but only
  if there's time for it alongside the active quests due around then. If there isn't,
  say so plainly instead of nudging him to take more on.
- An active quest needs more hours than are free before its deadline: say so early.
- An active quest has nothing left to do: add the next mission, or call it finished.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlmodel import Session, select

from . import crew_life, quests, schedule
from .models import ChecklistHold, Project

LOOKAHEAD_DAYS = 21
DEFAULT_MISSION_MINUTES = 120   # a mission with no estimate counts as about two hours
HEADROOM = 0.8                  # only call it a fit if it uses no more than 80% of the free time
COMPETES_WITHIN = timedelta(days=3)


def _deadline(log: quests.Log, quest: Project) -> date | None:
    dates = [quest.deadline] if quest.deadline else []
    dates += [task.due_date for task, _ in log.open_missions(quest.id) if task.due_date and not schedule.is_fixed(task)]
    return min(dates) if dates else None


def _hours_left(log: quests.Log, quest: Project) -> float:
    minutes = sum(task.estimate_minutes or DEFAULT_MISSION_MINUTES for task, _ in log.open_missions(quest.id)
                  if not schedule.is_fixed(task) and task.kind != "ongoing")
    return round(minutes / 60, 1)


def _held(session: Session, key: str, today: date) -> bool:
    hold = session.get(ChecklistHold, f"suggestion:{key}")
    return bool(hold and hold.later_until and hold.later_until > today)


def later(session: Session, key: str, days: int = 7) -> None:
    hold = session.get(ChecklistHold, f"suggestion:{key}") or ChecklistHold(key=f"suggestion:{key}")
    hold.later_until = crew_life.local_today(session) + timedelta(days=days)
    session.add(hold)
    session.commit()


def _when(day: date, today: date) -> str:
    gap = (day - today).days
    return "today" if gap == 0 else "tomorrow" if gap == 1 else f"in {gap} days ({day:%a %-d %b})"


def build(session: Session, now: datetime | None = None) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    today = crew_life.local_today(session)
    log = quests.Log(session)
    active = [quest for quest in quests.active_quests(log)]
    active_ids = {row.id for quest in active for row in log.subtree(quest.id)}
    horizon = today + timedelta(days=LOOKAHEAD_DAYS)
    availability = schedule.Availability(session, now, horizon)
    free_by: dict[date, float] = {}

    def free_until(day: date) -> float:
        if day not in free_by:
            free_by[day] = availability.free_hours(today, day)
        return free_by[day]

    active_rows = [(quest, _deadline(log, quest), _hours_left(log, quest)) for quest in active]
    found: list[dict] = []

    # Active quests that need more time than there is before their deadline.
    for quest, deadline, need in active_rows:
        if not deadline or deadline < today or deadline > horizon or need <= 0:
            continue
        earlier = sum(other_need for other, other_deadline, other_need in active_rows
                      if other.id != quest.id and other_deadline and other_deadline <= deadline)
        free = free_until(deadline)
        if need + earlier > free:
            found.append({"key": f"overloaded-{quest.id}-{deadline}", "kind": "warning", "weight": 80, "quest_id": quest.id,
                          "title": f"{quest.title} needs more time than you have",
                          "body": f"About {need:g}h of missions left, due {_when(deadline, today)}, and about {free:g}h free before then"
                                  + (f" (with {earlier:g}h going to other active quests)" if earlier else "") + ". Move the date, trim a mission, or clear some time?",
                          "actions": [{"label": "Open quest", "do": "open", "quest_id": quest.id}, {"label": "Plan my week", "do": "plan"}]})

    # Quests that aren't active, with a deadline coming.
    for quest in log.quests.values():
        if quest.id in active_ids or quest.status not in quests.WORKING or quests.is_day_job(log, quest):
            continue
        if quest.parent_id and log.quests.get(quest.parent_id) and log.quests[quest.parent_id].status in quests.WORKING and _deadline(log, log.quests[quest.parent_id]) == _deadline(log, quest):
            continue  # its parent carries the same deadline; suggest that one instead
        deadline = _deadline(log, quest)
        if not deadline or deadline < today or deadline > horizon:
            continue
        need = _hours_left(log, quest)
        if need <= 0:
            continue
        competing = [(other, other_deadline, other_need) for other, other_deadline, other_need in active_rows
                     if other_deadline and other_deadline <= deadline + COMPETES_WITHIN]
        committed = sum(row[2] for row in competing)
        free = free_until(deadline)
        if need + committed <= free * HEADROOM:
            alongside = f", enough alongside {', '.join(row[0].title for row in competing)}" if competing else ""
            found.append({"key": f"activate-{quest.id}-{deadline}", "kind": "activate", "weight": 60 + max(0, 21 - (deadline - today).days),
                          "quest_id": quest.id, "title": f"Make {quest.title} active?",
                          "body": f"It's due {_when(deadline, today)} and needs about {need:g}h. You have about {free:g}h free before then{alongside}.",
                          "actions": [{"label": "Make active", "do": "activate", "quest_id": quest.id}, {"label": "Open quest", "do": "open", "quest_id": quest.id}]})
        elif (deadline - today).days <= 7:
            busy_with = competing[0][0].title if competing else "what's already booked"
            found.append({"key": f"clash-{quest.id}-{deadline}", "kind": "warning", "weight": 70, "quest_id": quest.id,
                          "title": f"{quest.title} is due {_when(deadline, today)}",
                          "body": f"It needs about {need:g}h, but {busy_with} already needs most of your free time ({free:g}h) before then. "
                                  "Better to move its date than squeeze it in.",
                          "actions": [{"label": "Open quest", "do": "open", "quest_id": quest.id}]})

    # Quests whose date has passed: finished, or does it need a new date?
    for quest in log.quests.values():
        if quest.status not in quests.WORKING or quests.is_day_job(log, quest) or not quest.deadline or quest.deadline >= today:
            continue
        if log.open_missions(quest.id):
            found.append({"key": f"slipped-{quest.id}-{quest.deadline}", "kind": "warning", "weight": 65, "quest_id": quest.id,
                          "title": f"{quest.title}'s date has passed",
                          "body": f"It was due {quest.deadline:%a %-d %b} and still has missions open. Give it a new date?",
                          "actions": [{"label": "Open quest", "do": "open", "quest_id": quest.id}]})
        else:
            found.append({"key": f"finish-{quest.id}", "kind": "tidy", "weight": 50, "quest_id": quest.id,
                          "title": f"Is {quest.title} finished?",
                          "body": f"Its date ({quest.deadline:%a %-d %b}) has passed and there's nothing left to do in it.",
                          "actions": [{"label": "Mark finished", "do": "finish", "quest_id": quest.id}, {"label": "Open quest", "do": "open", "quest_id": quest.id}]})

    # Active quests with nothing left to do.
    for quest, _, _ in active_rows:
        if not log.open_missions(quest.id) and not (quest.deadline and quest.deadline < today):
            found.append({"key": f"empty-{quest.id}", "kind": "tidy", "weight": 30, "quest_id": quest.id,
                          "title": f"{quest.title} has no missions left",
                          "body": "Add the next mission, or mark the quest finished.",
                          "actions": [{"label": "Open quest", "do": "open", "quest_id": quest.id}]})

    found = [item for item in found if not _held(session, item["key"], today)]
    return sorted(found, key=lambda item: -item["weight"])
