"""The week's load, rest planning and wind-down (Phase 4, slice B). Plain rules, no AI.

- Load: the next 7 days, each light, normal or heavy, from the day type, calendar time (not the day job's own
  events: the day type covers those), missions due, invoices due and ghost blocks waiting.
- What could give: on a heavy day, missions due that aren't booked dates could move to the lightest day, and ghost
  blocks could be skipped. Marcus's own taps do it straight away; the Wellbeing Officer only proposes (approval card).
- Rest: "an evening off" (6–10 pm) or "a rest day" (8 am–10 pm) becomes a ghost block in Navigation. Once he
  confirms it, the crew stay quiet inside it, the same way calm mode works.
- Wind-down: a time he sets, and a routine (Phase 1 routines). At that time one reminder goes out, inside the daily
  budget and never in quiet hours. It's his own reminder, so calm mode doesn't hold it back.
"""
from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta, timezone

from sqlmodel import Session, select

from . import captains_log, day_context, habits, schedule
from .models import CalendarEvent, CrewMember, Invoice, Project, ProjectTask, ProposedBlock, Routine

ROOM = "observatory"
DAYS = 7
REST_TAG = "rest"
REST_KINDS = {"evening": ("Evening off", time(18), time(22)), "day": ("Rest day", time(8), time(22))}
BASE = {"office": 3.0, "show": 3.0, "wfh": 2.5, "deep_work": 2.0, "family": 1.0}
LIGHT, HEAVY = 3.0, 6.0
OPEN_INVOICE = {"sent", "draft", "overdue", "due"}
DONE = {"done", "complete", "completed"}
WINDDOWN_STEPS = [{"title": "Dim the lights", "minutes": 2}, {"title": "Look at tomorrow's top three", "minutes": 3},
                  {"title": "Phone on the charger, out of reach", "minutes": 1}, {"title": "Read or stretch", "minutes": 15}]
TIME = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _bounds(zone, day: date) -> tuple[datetime, datetime]:
    return (datetime.combine(day, time.min, zone).astimezone(timezone.utc),
            datetime.combine(day + timedelta(days=1), time.min, zone).astimezone(timezone.utc))


# ---------------------------------------------------------------- rest blocks

def rest_blocks(session: Session, start: datetime, end: datetime, statuses=("proposed", "approved")) -> list[ProposedBlock]:
    return list(session.exec(select(ProposedBlock).where(ProposedBlock.tags == REST_TAG, ProposedBlock.status.in_(statuses),
                                                         ProposedBlock.start_at < end, ProposedBlock.end_at > start)
                             .order_by(ProposedBlock.start_at)).all())


def resting_now(session: Session, now: datetime | None = None) -> ProposedBlock | None:
    """A confirmed evening off or rest day that covers now."""
    now = _aware(now or _now())
    return next(iter(rest_blocks(session, now, now + timedelta(seconds=1), statuses=("approved",))), None)


def plan_rest(session: Session, day: date, kind: str, created_by: str = "you") -> ProposedBlock:
    if kind not in REST_KINDS:
        raise ValueError("Pick an evening off or a rest day.")
    zone = day_context.zone_for(session)
    if day < _now().astimezone(zone).date():
        raise ValueError("That day has passed.")
    title, start_time, end_time = REST_KINDS[kind]
    start = datetime.combine(day, start_time, zone).astimezone(timezone.utc)
    end = datetime.combine(day, end_time, zone).astimezone(timezone.utc)
    same = rest_blocks(session, start, end)
    if same:  # asking twice, or a rest day over an evening off: keep the one already there
        return same[0]
    classifier = schedule.Classifier(session)
    clashes = [event.title for event in session.exec(select(CalendarEvent).where(CalendarEvent.start_at < end, CalendarEvent.end_at > start,
                                                                                  CalendarEvent.all_day.is_(False))).all()
               if classifier.role(event) != "day_job"]
    reason = "Protected time: the crew stay quiet."
    if clashes:
        reason += " Clashes with " + ", ".join(clashes[:3]) + "."
    block = ProposedBlock(title=title, start_at=start, end_at=end, reason=reason, created_by=created_by, room=ROOM,
                          track="life", tags=REST_TAG, source="rule:rest")
    session.add(block)
    session.commit()
    session.refresh(block)
    return block


# ---------------------------------------------------------------- load

def _level(score: float, day_type: str, rest: bool) -> str:
    if rest or day_type in {"day_off", "sick"}:
        return "rest" if rest else "light"
    return "heavy" if score >= HEAVY else "light" if score < LIGHT else "normal"


def week(session: Session, now: datetime | None = None, days: int = DAYS) -> dict:
    now = _aware(now or _now())
    zone = day_context.zone_for(session)
    today = now.astimezone(zone).date()
    last = today + timedelta(days=days - 1)
    span_start, _ = _bounds(zone, today)
    _, span_end = _bounds(zone, last)
    classifier = schedule.Classifier(session)
    rests = rest_blocks(session, span_start, span_end)
    rest_uids = {block.external_uid for block in rests if block.external_uid}
    events = [event for event in session.exec(select(CalendarEvent).where(CalendarEvent.start_at < span_end, CalendarEvent.end_at > span_start)).all()
              if not event.all_day and event.uid not in rest_uids and classifier.role(event) != "day_job"]
    projects = {row.id: row for row in session.exec(select(Project)).all()
                if row.status.strip().lower() not in DONE | {"archived"}}
    missions = [task for task in session.exec(select(ProjectTask).where(ProjectTask.due_date >= today, ProjectTask.due_date <= last)).all()
                if task.status.strip().lower() not in DONE and task.project_id in projects]
    invoices = [row for row in session.exec(select(Invoice).where(Invoice.due_on >= today, Invoice.due_on <= last)).all()
                if row.status in OPEN_INVOICE]
    ghosts = list(session.exec(select(ProposedBlock).where(ProposedBlock.status == "proposed", ProposedBlock.tags != REST_TAG,
                                                           ProposedBlock.start_at < span_end, ProposedBlock.end_at > span_start)).all())
    out = []
    for offset in range(days):
        day = today + timedelta(days=offset)
        start, end = _bounds(zone, day)
        info = day_context.Day(session, day, zone, classifier)

        def inside(row) -> bool:
            return _aware(row.start_at) < end and _aware(row.end_at) > start

        day_events = [event for event in events if inside(event)]
        minutes = sum(int((min(_aware(e.end_at), end) - max(_aware(e.start_at), start)).total_seconds() // 60) for e in day_events)
        day_missions = [task for task in missions if task.due_date == day]
        day_invoices = [row for row in invoices if row.due_on == day]
        day_ghosts = [block for block in ghosts if inside(block)]
        day_rest = [block for block in rests if inside(block)]
        score = BASE.get(info.key, 0.0) + minutes / 60 + 0.75 * len(day_missions) + 0.5 * len(day_invoices) + 0.5 * len(day_ghosts)
        # A confirmed rest day makes the day "rest"; an evening off just shows on it.
        level = _level(score, info.key, any(block.status == "approved" and _aware(block.end_at) - _aware(block.start_at) >= timedelta(hours=8)
                                            for block in day_rest))
        parts = []
        if day_events:
            parts.append(f"{len(day_events)} event{'s' if len(day_events) != 1 else ''}")
        if day_missions:
            parts.append(f"{len(day_missions)} due")
        if day_invoices:
            parts.append(f"{len(day_invoices)} invoice{'s' if len(day_invoices) != 1 else ''}")
        out.append({
            "date": day.isoformat(), "weekday": day.strftime("%a"), "day_type": info.key,
            "day_label": day_context.DAY_TYPES.get(info.key, info.key), "level": level, "score": round(score, 1),
            "summary": ", ".join(parts) or "Nothing booked", "event_minutes": minutes,
            "events": [{"title": e.title, "start_at": _aware(e.start_at).isoformat()} for e in sorted(day_events, key=lambda e: _aware(e.start_at))][:6],
            "missions": [{"id": t.id, "title": t.title, "quest": projects[t.project_id].title, "fixed": schedule.is_fixed(t)} for t in day_missions],
            "invoices": [{"id": row.id, "title": row.title} for row in day_invoices],
            "ghosts": [{"id": block.id, "title": block.title} for block in day_ghosts],
            "rest": [{"id": block.id, "title": block.title, "status": block.status} for block in day_rest],
        })
    return {"days": out, "could_give": could_give(out), "heavy_days": sum(1 for d in out if d["level"] == "heavy")}


def could_give(days: list[dict]) -> list[dict]:
    """On heavy days: missions that aren't booked dates could move to the lightest later day; ghost blocks could be skipped."""
    out = []
    for index, day in enumerate(days):
        if day["level"] != "heavy":
            continue
        later = [d for d in days[index + 1:] if d["level"] in {"light", "normal"}]
        target = min(later, key=lambda d: d["score"]) if later else None
        for mission in day["missions"]:
            if mission["fixed"] or target is None:
                continue
            out.append({"kind": "move", "task_id": mission["id"], "title": mission["title"], "detail": mission["quest"],
                        "from": day["date"], "to": target["date"],
                        "label": f"Move to {datetime.fromisoformat(target['date']).strftime('%a')}"})
        for ghost in day["ghosts"]:
            out.append({"kind": "skip", "block_id": ghost["id"], "title": ghost["title"], "detail": "Ghost block, not confirmed",
                        "from": day["date"], "label": "Skip it"})
    return out[:8]


def move_mission(session: Session, task_id: int, to: date) -> ProjectTask:
    task = session.get(ProjectTask, task_id)
    if task is None:
        raise LookupError("That mission isn't there any more.")
    if schedule.is_fixed(task):
        raise ValueError("That's a booked date; it can't move.")
    task.due_date, task.updated_at = to, _now()
    session.add(task)
    session.commit()
    session.refresh(task)
    return task


def chat_context(session: Session) -> str:
    """For the Wellbeing Officer's chat: the week, how he's been, calm and rest."""
    from . import observatory
    data = week(session)
    lines = [f"- {d['weekday']} {d['date']}: {d['level']} ({d['day_label']}; {d['summary']})" for d in data["days"]]
    gives = [f"- {g['title']} ({g['detail']}): could {g['label'].lower()}" for g in data["could_give"]]
    recent = observatory.recent_checkins(session, days=7)
    feel = (f"Check-ins this week: {len(recent)}; latest mood {recent[0].mood}/5, energy {recent[0].energy}/5." if recent
            else "No check-ins this week.")
    calm = observatory.calm_json(session)
    return ("The week ahead (light/normal/heavy, plain rules):\n" + "\n".join(lines)
            + ("\nWhat could give on heavy days (Marcus decides; propose changes with tools for approval):\n" + "\n".join(gives) if gives else "")
            + f"\n{feel}" + (f"\nCalm mode: {calm['label']}." if calm else "")
            + f"\nWins this week so far: {captains_log.this_week_count(session)}.")


# ---------------------------------------------------------------- wind-down

def set_winddown(session: Session, at: str | None = None, create_routine: bool = False) -> dict:
    row = captains_log.settings(session)
    if at is not None:
        at = at.strip()
        if at and not TIME.match(at):
            raise ValueError("Use a time like 21:30.")
        row.winddown_time = at
    if create_routine and not _routine(session, row):
        routine = habits.add_routine(session, "Wind-down", WINDDOWN_STEPS, cadence="daily", time_segment="wind_down", room=ROOM)
        row.winddown_routine_id = routine.id
    row.updated_at = _now()
    session.add(row)
    session.commit()
    return winddown_json(session)


def _routine(session: Session, row) -> Routine | None:
    if row.winddown_routine_id:
        routine = session.get(Routine, row.winddown_routine_id)
        if routine and routine.active:
            return routine
    found = session.exec(select(Routine).where(Routine.time_segment == "wind_down", Routine.active.is_(True)).order_by(Routine.id)).first()
    if found and row.winddown_routine_id != found.id:
        row.winddown_routine_id = found.id
        session.add(row)
        session.commit()
    return found


def winddown_json(session: Session) -> dict:
    row = captains_log.settings(session)
    routine = _routine(session, row)
    return {"time": row.winddown_time or None,
            "routine": {"id": routine.id, "title": routine.title} if routine else None}


def winddown_due(session: Session, now: datetime | None = None) -> bool:
    """True in the 15 minutes from the wind-down time. The caller checks the budget, quiet hours and the source key."""
    row = captains_log.settings(session)
    if not row.winddown_time:
        return False
    local = _aware(now or _now()).astimezone(day_context.zone_for(session))
    hour, minute = (int(part) for part in row.winddown_time.split(":"))
    at = local.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return at <= local < at + timedelta(minutes=15)


def wellbeing_member(session: Session) -> CrewMember | None:
    return session.exec(select(CrewMember).where(CrewMember.seat == "wellbeing_officer", CrewMember.active.is_(True))).first()
