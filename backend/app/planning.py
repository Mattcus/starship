"""Deterministic week planning: fit open tasks into free working time."""
import os
from datetime import date, datetime, time, timedelta, timezone
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlmodel import Session, select

from . import calendar_service
from .models import CalendarEvent, CalendarSyncStatus, CrewMember, Project, ProjectTask, ProposedBlock

PRIORITY = {"high": 0, "medium": 1, "low": 2}
BUFFER = timedelta(minutes=15)
MIN_BLOCK = timedelta(minutes=30)


def _aware(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _daily_focus_minutes() -> int:
    try:
        return max(60, min(600, int(os.getenv("PLAN_DAILY_FOCUS_MINUTES", "240"))))
    except ValueError:
        return 240


def _free_windows(day: date, zone: ZoneInfo, busy: list[tuple[datetime, datetime]], now: datetime) -> list[tuple[datetime, datetime]]:
    hours = calendar_service.working_hours()
    start = datetime.combine(day, time.fromisoformat(hours["start"]), zone)
    end = datetime.combine(day, time.fromisoformat(hours["end"]), zone)
    start = max(start, (now + timedelta(minutes=30)).astimezone(zone))
    if start >= end:
        return []
    windows, cursor = [], start
    for busy_start, busy_end in sorted(busy):
        busy_start, busy_end = busy_start.astimezone(zone) - BUFFER, busy_end.astimezone(zone) + BUFFER
        if busy_end <= cursor or busy_start >= end:
            continue
        if busy_start > cursor:
            windows.append((cursor, min(busy_start, end)))
        cursor = max(cursor, busy_end)
    if cursor < end:
        windows.append((cursor, end))
    return [(a, b) for a, b in windows if b - a >= MIN_BLOCK]


def plan_week(session: Session, *, days: int = 7, now: datetime | None = None) -> dict:
    """Propose work blocks for the coming week. Nothing is written to the calendar."""
    now = now or datetime.now(timezone.utc)
    hours = calendar_service.working_hours()
    zone = ZoneInfo(hours["timezone"])
    first_day = now.astimezone(zone).date()
    horizon_end = datetime.combine(first_day + timedelta(days=days), time.min, zone)

    events = session.exec(select(CalendarEvent).where(CalendarEvent.end_at >= now, CalendarEvent.start_at < horizon_end,
                                                      calendar_service.busy_event_clause())).all()
    blocks = session.exec(select(ProposedBlock).where(ProposedBlock.status.in_(["proposed", "approved"]),
                                                      ProposedBlock.end_at >= now, ProposedBlock.start_at < horizon_end)).all()
    busy = [(_aware(row.start_at), _aware(row.end_at)) for row in [*events, *blocks]]
    already_planned = {row.task_id for row in blocks if row.task_id}

    projects = {p.id: p for p in session.exec(select(Project).where(Project.status == "active")).all()}
    tasks = [task for task in session.exec(select(ProjectTask).where(ProjectTask.status.in_(["todo", "in_progress"]))).all()
             if task.project_id in projects and task.id not in already_planned]
    tasks.sort(key=lambda task: (task.due_date or date.max, PRIORITY.get(projects[task.project_id].priority, 1),
                                 0 if task.status == "in_progress" else 1, task.id or 0))

    planner = session.exec(select(CrewMember).where(CrewMember.name == "Eleanor", CrewMember.active.is_(True))).first()
    batch = uuid4().hex[:12]
    focus_cap = timedelta(minutes=_daily_focus_minutes())
    planned_per_day: dict[date, timedelta] = {}
    created: list[ProposedBlock] = []
    unplaced: list[ProjectTask] = []
    for task in tasks:
        duration = timedelta(minutes=max(30, min(120, task.estimate_minutes or 60)))
        placed = False
        for offset in range(days):
            day = first_day + timedelta(days=offset)
            if day.isoweekday() not in hours["days"]:
                continue
            # Work on a task before its due date; overdue tasks take the first free slot.
            if task.due_date and task.due_date >= first_day and day > task.due_date:
                continue
            if planned_per_day.get(day, timedelta()) + duration > focus_cap:
                continue
            for window_start, window_end in _free_windows(day, zone, busy, now):
                if window_end - window_start >= duration:
                    start, end = window_start.astimezone(timezone.utc), (window_start + duration).astimezone(timezone.utc)
                    project = projects[task.project_id]
                    block = ProposedBlock(title=f"{project.title}: {task.title}"[:240], start_at=start, end_at=end,
                                          project_id=project.id, task_id=task.id, plan_batch=batch,
                                          created_by=planner.name if planner else "Planner",
                                          reason=("Due " + task.due_date.isoformat() + ". " if task.due_date else "")
                                          + f"{project.priority.title()} priority project.")
                    session.add(block)
                    created.append(block)
                    busy.append((start, end))
                    planned_per_day[day] = planned_per_day.get(day, timedelta()) + duration
                    placed = True
                    break
            if placed:
                break
        if not placed:
            unplaced.append(task)
    session.commit()
    for block in created:
        session.refresh(block)
    sync = session.get(CalendarSyncStatus, 1)
    synced = _aware(sync.synced_at) if sync else None
    return {"batch": batch, "blocks": [block.model_dump(mode="json") for block in created],
            "unplaced": [{"id": task.id, "title": task.title, "project": projects[task.project_id].title} for task in unplaced[:20]],
            "daily_focus_minutes": int(focus_cap.total_seconds() // 60),
            "calendar_fresh": bool(synced and now - synced <= timedelta(hours=24)),
            "calendar_last_sync": synced.isoformat() if synced else None}
