"""Deterministic week planning: fit open tasks into free working time."""
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlmodel import Session, select

from . import calendar_service, schedule
from .models import CalendarSyncStatus, CrewMember, Project, ProjectTask, ProposedBlock

PRIORITY = {"main": -1, "high": 0, "medium": 1, "low": 2}
UNDATED_PER_PROJECT = 2


def _aware(value: datetime) -> datetime:
    return schedule.aware(value)


def plan_week(session: Session, *, days: int = 7, now: datetime | None = None) -> dict:
    """Propose work blocks for the coming week around what's already booked. Nothing is written to the calendar."""
    now = now or datetime.now(timezone.utc)
    zone = ZoneInfo(calendar_service.working_hours()["timezone"])
    first_day = now.astimezone(zone).date()
    last_day = first_day + timedelta(days=days - 1)
    available = schedule.Availability(session, now, last_day)
    already_planned = {row.task_id for row in available.blocks if row.task_id}

    projects = {p.id: p for p in session.exec(select(Project).where(Project.status == "active")).all()}
    open_tasks = [task for task in session.exec(select(ProjectTask).where(ProjectTask.status.in_(["todo", "in_progress"]))
                                                .order_by(ProjectTask.created_at, ProjectTask.id)).all() if task.project_id in projects]
    work_tasks = [task for task in open_tasks if not schedule.is_fixed(task)]
    booked = schedule.bookings(available, work_tasks)
    covered = {task_id for row in booked.values() for task_id in row["covered"]}

    tasks = [task for task in work_tasks if task.id not in already_planned and task.id not in covered]
    tasks.sort(key=lambda task: (task.due_date or date.max, PRIORITY.get(projects[task.project_id].priority, 1),
                                 0 if task.status == "in_progress" else 1, task.position, task.id or 0))

    planner = session.exec(select(CrewMember).where(CrewMember.name == "Eleanor", CrewMember.active.is_(True))).first()
    batch = uuid4().hex[:12]
    planned_per_day: dict[date, timedelta] = {}
    undated_per_project: dict[int, int] = {}
    created: list[ProposedBlock] = []
    unplaced: list[ProjectTask] = []
    held_back = 0
    for task in tasks:
        # Undated work is done in order, so a long task list waits its turn rather than filling the week.
        if not task.due_date:
            # Sessions already booked are for what's next on that project, so later steps can wait for them.
            if booked.get(task.project_id, {}).get("covered") or undated_per_project.get(task.project_id, 0) >= UNDATED_PER_PROJECT:
                held_back += 1
                continue
            undated_per_project[task.project_id] = undated_per_project.get(task.project_id, 0) + 1
        duration = timedelta(minutes=max(30, min(120, task.estimate_minutes or 60)))
        placed = False
        for offset in range(days):
            day = first_day + timedelta(days=offset)
            # Work on a task before its due date; overdue tasks take the first free slot.
            if task.due_date and task.due_date >= first_day and day > task.due_date:
                continue
            if planned_per_day.get(day, timedelta()) + duration > available.daily_limit(day):
                continue
            for window_start, window_end in available.free_windows(day):
                if window_end - window_start >= duration:
                    start, end = window_start.astimezone(timezone.utc), (window_start + duration).astimezone(timezone.utc)
                    project = projects[task.project_id]
                    block = ProposedBlock(title=f"{project.title}: {task.title}"[:240], start_at=start, end_at=end,
                                          project_id=project.id, task_id=task.id, plan_batch=batch,
                                          created_by=planner.name if planner else "Planner",
                                          reason=("Due " + task.due_date.isoformat() + ". " if task.due_date else "")
                                          + f"{'Main focus' if project.priority == 'main' else project.priority.title() + ' priority'} project.")
                    session.add(block)
                    created.append(block)
                    available.busy.append((start, end))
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
    task_titles = {task.id: task.title for task in work_tasks}
    already_booked = [{"project_id": project_id, "project": projects[project_id].title, "hours": round(row["minutes"] / 60, 1), "sessions": len(row["events"]),
                       "next_at": schedule.aware(row["events"][0].start_at).isoformat(),
                       "covers": [task_titles[task_id] for task_id in row["covered"] if task_id in task_titles][:5]}
                      for project_id, row in booked.items() if project_id in projects]
    already_booked.sort(key=lambda row: -row["hours"])
    focus = schedule.focus_on(available.focus, first_day) or schedule.focus_on(available.focus, last_day)
    sync = session.get(CalendarSyncStatus, 1)
    synced = _aware(sync.synced_at) if sync else None
    return {"batch": batch, "blocks": [block.model_dump(mode="json") for block in created],
            "unplaced": [{"id": task.id, "title": task.title, "project": projects[task.project_id].title} for task in unplaced[:20]],
            "already_booked": already_booked, "held_back": held_back,
            "focus": [{"project": project.title, "until": project.focus_until.isoformat() if project.focus_until else None, "all_in": project.focus_all_in} for project in focus],
            "free_hours": available.free_hours(first_day, last_day),
            "daily_focus_minutes": available.settings.daily_focus_minutes,
            "calendar_fresh": bool(synced and now - synced <= timedelta(hours=24)),
            "calendar_last_sync": synced.isoformat() if synced else None}
