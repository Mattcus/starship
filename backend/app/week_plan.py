"""Sunday planning (catch-up slice B, design §6): about ten minutes with Navigator. Plain rules, no AI.

1. Look back: the week's wins, what slipped (missions that fell due and weren't done, commitments left open), and how
   the week felt (1 to 5, his own answer).
2. Pick the week's focus: one or two active goals. Their quests score higher on the Bridge all week.
3. The week's suggested blocks: accept, move or skip (the Navigation routes).
4. What's coming up: events, deadlines, birthdays and key dates, life admin and bills, invoices, the Scout's picks.
5. Lock it in.

On a Sunday it plans the week starting tomorrow; any other day it plans the week it's in.
"""
from __future__ import annotations

import json
from datetime import date, datetime, time, timedelta, timezone

from sqlmodel import Session, select

from . import captains_log, crew_life, day_context, navigation, quarters, schedule, vault
from .models import (AdminItem, CalendarEvent, Commitment, CrewMember, Goal, Invoice, KeyDate, Person, Project, ProjectTask,
                     ProposedBlock, WeekPlan)

MAX_FOCUS = 2
SKIP_ROLES = {"day_job", "reminder", "routine"}
DONE = {"done", "complete", "completed"}
LIST = 12


def week_start(today: date) -> date:
    """The week being planned: next Monday on a Sunday, otherwise this week's Monday."""
    return today + timedelta(days=1) if today.weekday() == 6 else today - timedelta(days=today.weekday())


def current_week(today: date) -> date:
    """The week a day belongs to (Monday to Sunday), for the Bridge's focus boost."""
    return today - timedelta(days=today.weekday())


def _row(session: Session, start: date) -> WeekPlan | None:
    return session.get(WeekPlan, start)


def _ids(row: WeekPlan | None) -> list[int]:
    try:
        value = json.loads(row.focus_goal_ids) if row else []
    except (TypeError, json.JSONDecodeError):
        return []
    return [int(item) for item in value if isinstance(item, int)][:MAX_FOCUS] if isinstance(value, list) else []


def focus_goal_ids(session: Session, today: date) -> list[int]:
    return _ids(_row(session, current_week(today)))


def focus_quests(session: Session, today: date) -> dict[int, str]:
    """Quest id → the focus goal's title, for every quest under this week's focus goals."""
    ids = focus_goal_ids(session, today)
    if not ids:
        return {}
    goals = {goal.id: goal for goal in session.exec(select(Goal).where(Goal.id.in_(ids))).all()}
    out: dict[int, str] = {}
    for project in session.exec(select(Project).where(Project.goal_id.in_(ids))).all():
        out[project.id] = goals[project.goal_id].title
    for goal in goals.values():
        if goal.quest_id:
            out.setdefault(goal.quest_id, goal.title)
    return out


def save(session: Session, start: date, focus: list[int] | None = None, energy: int | None = None,
         clear_energy: bool = False) -> WeekPlan:
    """Set the focus goals and/or the week's energy. Safe to repeat (the phone queues it offline)."""
    row = _row(session, start) or WeekPlan(week_start=start)
    if focus is not None:
        active = {goal.id for goal in session.exec(select(Goal).where(Goal.status == "active")).all()}
        picked: list[int] = []
        for goal_id in focus:
            if goal_id not in active:
                raise ValueError("That goal isn't active")
            if goal_id not in picked:
                picked.append(goal_id)
        if len(picked) > MAX_FOCUS:
            raise ValueError("Pick one or two goals")
        row.focus_goal_ids = json.dumps(picked)
    if clear_energy:
        row.energy = None
    elif energy is not None:
        if not 1 <= energy <= 5:
            raise ValueError("Energy is 1 to 5")
        row.energy = energy
    row.updated_at = datetime.now(timezone.utc)
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def lock(session: Session, start: date) -> WeekPlan:
    row = _row(session, start) or WeekPlan(week_start=start)
    if row.locked_at is None:
        row.locked_at = datetime.now(timezone.utc)
    row.updated_at = datetime.now(timezone.utc)
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


# ---------------------------------------------------------------- the screen

def navigator(session: Session) -> dict | None:
    member = session.exec(select(CrewMember).where(CrewMember.seat == "navigator", CrewMember.active.is_(True))).first()
    return {"id": member.id, "name": member.name} if member else None


def look_back(session: Session, today: date, row: WeekPlan | None) -> dict:
    since = today - timedelta(days=6)
    wins = captains_log.collect(session, since, today)
    titles = {project.id: project.title for project in session.exec(select(Project)).all()}
    slipped = [{"title": task.title, "detail": titles.get(task.project_id, ""), "due": task.due_date.isoformat()}
               for task in session.exec(select(ProjectTask).where(ProjectTask.due_date >= since, ProjectTask.due_date < today)
                                        .order_by(ProjectTask.due_date)).all()
               if task.status.strip().lower() not in DONE]
    slipped += [{"title": item.title, "detail": "You said you'd do it", "due": item.for_date.isoformat()}
                for item in session.exec(select(Commitment).where(Commitment.for_date >= since, Commitment.for_date < today,
                                                                  Commitment.status == "open")).all()]
    return {"wins": [{"title": win["title"], "detail": win.get("detail", ""), "symbol": win["symbol"]} for win in wins[:LIST]],
            "win_count": len(wins), "slipped": slipped[:LIST], "slipped_count": len(slipped),
            "energy": row.energy if row else None}


def _iso(value: datetime) -> str:
    return schedule.aware(value).isoformat(timespec="seconds")


def coming_up(session: Session, start: date, today: date | None = None) -> list[dict]:
    """Everything left in the week worth knowing about, by day (from today when planning mid-week).
    Each is {kind, title, detail, date, at?, symbol}."""
    end = start + timedelta(days=6)
    start = max(start, today or start)
    zone = day_context.zone_for(session)
    first = datetime.combine(start, time.min, zone).astimezone(timezone.utc)
    last = datetime.combine(end + timedelta(days=1), time.min, zone).astimezone(timezone.utc)
    classifier = schedule.Classifier(session)
    rows: list[dict] = []
    for event in session.exec(select(CalendarEvent).where(CalendarEvent.start_at < last, CalendarEvent.end_at > first)
                              .order_by(CalendarEvent.start_at)).all():
        if classifier.role(event) in SKIP_ROLES:
            continue
        local = schedule.aware(event.start_at).astimezone(zone)
        rows.append({"kind": "event", "title": event.title or "Event", "detail": "",
                     "date": max(local.date(), start).isoformat(), "at": None if event.all_day else _iso(event.start_at),
                     "symbol": "calendar"})
    titles = {project.id: project for project in session.exec(select(Project)).all()}
    for task in session.exec(select(ProjectTask).where(ProjectTask.due_date >= start, ProjectTask.due_date <= end)).all():
        if task.status.strip().lower() in DONE:
            continue
        quest = titles.get(task.project_id)
        rows.append({"kind": "deadline", "title": task.title, "detail": quest.title if quest else "", "date": task.due_date.isoformat(),
                     "at": None, "symbol": "flag.fill"})
    for project in titles.values():
        if project.deadline and start <= project.deadline <= end and project.status.strip().lower() not in DONE:
            rows.append({"kind": "deadline", "title": f"{project.title} is due", "detail": "Quest deadline",
                         "date": project.deadline.isoformat(), "at": None, "symbol": "flag.checkered"})
    people = {person.id: person for person in session.exec(select(Person)).all()}
    for row in session.exec(select(KeyDate).where(KeyDate.archived.is_(False))).all():
        on = quarters.next_on(row.month, row.day, start)
        if on > end:
            continue
        person = people.get(row.person_id or 0)
        if row.kind == "birthday":
            title = f"{person.name}'s birthday" if person else "A birthday"
            turning = f"Turning {on.year - row.year}" if row.year else ""
        else:
            title, turning = row.title or ("Anniversary" if row.kind == "anniversary" else "Key date"), ""
        rows.append({"kind": "date", "title": title, "detail": turning, "date": on.isoformat(), "at": None,
                     "symbol": "gift.fill" if row.kind == "birthday" else "heart.fill"})
    for item in session.exec(select(AdminItem).where(AdminItem.archived.is_(False), AdminItem.status == "open",
                                                     AdminItem.due >= start, AdminItem.due <= end)).all():
        bill = item.cost_cents is not None and item.kind == "renewal"
        rows.append({"kind": "bill" if bill else "admin", "title": item.title,
                     "detail": vault.money(item.cost_cents) if bill else item.kind.capitalize(), "date": item.due.isoformat(),
                     "at": None, "symbol": "creditcard.fill" if bill else "doc.text.fill"})
    for invoice in session.exec(select(Invoice).where(Invoice.status == "sent", Invoice.due_on.is_not(None),
                                                      Invoice.due_on <= end)).all():
        overdue = invoice.due_on < start
        rows.append({"kind": "invoice", "title": f"{invoice.title} ({vault.money(invoice.amount_cents)})",
                     "detail": "Overdue: worth a chase" if overdue else "Due to be paid", "date": max(invoice.due_on, start).isoformat(),
                     "at": None, "symbol": "dollarsign.circle.fill"})
    rows.sort(key=lambda row: (row["date"], row["at"] or "", row["kind"]))
    return rows


def scout_picks(session: Session) -> list[dict]:
    try:
        from . import scout
        digest = scout.digest(session)
    except Exception:  # the Scout is a nice-to-have in the plan
        return []
    return [{"id": pick.get("id"), "title": pick.get("title", ""), "detail": pick.get("reason", ""),
             "closes_this_week": bool(pick.get("closes_this_week"))} for pick in digest.get("picks", [])[:3]]


def blocks(session: Session, start: date) -> list[dict]:
    zone = day_context.zone_for(session)
    first = datetime.combine(start, time.min, zone).astimezone(timezone.utc)
    last = datetime.combine(start + timedelta(days=7), time.min, zone).astimezone(timezone.utc)
    view = navigation.Agenda(session)
    return [view.block_json(block) for block in session.exec(select(ProposedBlock).where(
        ProposedBlock.status == "proposed", ProposedBlock.start_at >= max(first, datetime.now(timezone.utc)),
        ProposedBlock.start_at < last).order_by(ProposedBlock.start_at)).all()]


def plan_json(row: WeekPlan | None, start: date) -> dict:
    return {"week_start": start.isoformat(), "focus_goal_ids": _ids(row), "energy": row.energy if row else None,
            "locked_at": _iso(row.locked_at) if row and row.locked_at else None}


def screen(session: Session, now: datetime | None = None) -> dict:
    today = crew_life.local_today(session) if now is None else now.astimezone(day_context.zone_for(session)).date()
    start = week_start(today)
    row = _row(session, start)
    goals = session.exec(select(Goal).where(Goal.status == "active").order_by(Goal.id)).all()
    return {
        "week_start": start.isoformat(),
        "label": f"Week of {start.strftime('%-d %B')}",
        "navigator": navigator(session),
        "look_back": look_back(session, today, row),
        "goals": [{"id": goal.id, "title": goal.title, "area": goal.area, "why": goal.why} for goal in goals],
        "blocks": blocks(session, start),
        "coming_up": coming_up(session, start, today),
        "scout": scout_picks(session),
        "plan": plan_json(row, start),
    }


def bridge_line(session: Session, today: date) -> dict:
    """For the Bridge: offer the plan on a Sunday until it's locked in, and name this week's focus."""
    start = week_start(today)
    row = _row(session, start)
    titles = {goal.id: goal.title for goal in session.exec(select(Goal)).all()}
    focus = [titles[goal_id] for goal_id in focus_goal_ids(session, today) if goal_id in titles]
    guide = navigator(session)
    return {"week_start": start.isoformat(), "offer": today.weekday() == 6 and not (row and row.locked_at),
            "locked": bool(row and row.locked_at), "focus": focus, "navigator": guide["name"] if guide else None}
