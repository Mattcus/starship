"""The Studio for the iPhone app: a project in full, mission and step editing, and the "nothing scheduled" card.

Rules only (core principle 1). Every write is safe to repeat, because the phone's offline queue may resend:
adds carry the phone's client_id and come back as the same row; reorders and edits just set values.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone

from sqlmodel import Session, select

from . import day_context, paid_work, quests, rooms, schedule, tools
from .models import CalendarEvent, MissionStep, Project, ProjectTask, ProposedBlock

STATUSES = {"todo", "in_progress", "blocked", "done"}
# Days that belong to creative work. Days off boost creative prompts (a decision Marcus made).
CREATIVE_DAYS = {"day_off", "deep_work"}


def _iso_date(value: date | None) -> str | None:
    return value.isoformat() if value else None


def step_json(step: MissionStep) -> dict:
    return {"id": step.id, "title": step.title, "done": step.done, "position": step.position}


def mission_json(task: ProjectTask, steps: list[MissionStep]) -> dict:
    return {"id": task.id, "title": task.title, "status": task.status, "kind": task.kind, "description": task.description,
            "due_date": _iso_date(task.due_date), "estimate_minutes": task.estimate_minutes, "position": task.position,
            "steps": [step_json(step) for step in steps]}


def project_detail(session: Session, project: Project) -> dict:
    tasks = tools.list_project_tasks(session, project.id)
    ids = [task.id for task in tasks]
    steps: dict[int, list[MissionStep]] = {task_id: [] for task_id in ids}
    if ids:
        for step in session.exec(select(MissionStep).where(MissionStep.task_id.in_(ids)).order_by(MissionStep.position, MissionStep.id)).all():
            steps[step.task_id].append(step)
    open_tasks = [task for task in tasks if task.status != "done"]
    next_actions = []
    for task in open_tasks[:3]:
        step = next((row for row in steps[task.id] if not row.done), None)
        next_actions.append({"mission_id": task.id, "title": step.title if step else task.title,
                             "mission": task.title if step else "", "due_date": _iso_date(task.due_date)})
    room, track = rooms.Placer(session).place(project)
    info = [row for row in (
        ("Category", project.category if project.category and project.category != "General" else ""),
        ("Kind of work", project.work_type.replace("_", " ") if project.work_type and project.work_type != "unspecified" else ""),
        ("Priority", "Main focus" if project.priority == "main" else project.priority.title()),
        ("Repeats", project.cadence),
        ("Expected income", f"${project.expected_income_cents / 100:,.0f}" if project.expected_income_cents else ""),
    ) if row[1]]
    return {"id": project.id, "title": project.title, "description": project.description, "notes": project.notes,
            "status": project.status, "progress": project.progress, "deadline": _iso_date(project.deadline),
            "priority": project.priority, "quest_type": project.quest_type, "room": room, "track": track,
            "key_info": [{"label": label, "value": value} for label, value in info],
            "next_actions": next_actions, "missions_open": len(open_tasks), "missions_done": len(tasks) - len(open_tasks),
            "missions": [mission_json(task, steps[task.id]) for task in tasks],
            "pay": paid_work.project_pay(session, project, tasks)}


# ---------------------------------------------------------------- missions

def add_mission(session: Session, project: Project, title: str, client_id: str = "", due_date: date | None = None) -> ProjectTask:
    if client_id:
        existing = session.exec(select(ProjectTask).where(ProjectTask.client_id == client_id)).first()
        if existing:
            return existing
    task = ProjectTask(project_id=project.id, title=title.strip()[:240], due_date=due_date, client_id=client_id)
    return tools.create_project_task(session, project.id, task, source="user")


def edit_mission(session: Session, task: ProjectTask, changes: dict) -> ProjectTask:
    if "status" in changes and changes["status"] not in STATUSES:
        raise ValueError("Unsupported status")
    if "title" in changes:
        changes["title"] = str(changes["title"]).strip()[:240]
        if not changes["title"]:
            raise ValueError("A mission needs a title")
    return tools.update_project_task(session, task.id, changes)


def order_missions(session: Session, project: Project, ids: list[int]) -> None:
    """Put missions in Marcus's order. Any not named (added elsewhere meanwhile) keep their order after these."""
    tasks = tools.list_project_tasks(session, project.id)
    by_id = {task.id: task for task in tasks}
    ordered = [by_id[task_id] for task_id in dict.fromkeys(ids) if task_id in by_id]
    ordered += [task for task in tasks if task not in ordered]
    for position, task in enumerate(ordered, start=1):
        if task.position != position:
            task.position = position
            session.add(task)
    session.commit()


# ---------------------------------------------------------------- steps

def add_step(session: Session, task: ProjectTask, title: str, client_id: str = "") -> MissionStep:
    if client_id:
        existing = session.exec(select(MissionStep).where(MissionStep.client_id == client_id)).first()
        if existing:
            return existing
    last = session.exec(select(MissionStep.position).where(MissionStep.task_id == task.id).order_by(MissionStep.position.desc())).first()
    step = MissionStep(task_id=task.id, title=title.strip()[:240], position=(last or 0) + 1, client_id=client_id)
    session.add(step)
    session.commit()
    session.refresh(step)
    return step


def edit_step(session: Session, step: MissionStep, title: str | None = None, done: bool | None = None) -> MissionStep:
    if title is not None:
        if not title.strip():
            raise ValueError("A step needs a title")
        step.title = title.strip()[:240]
    if done is not None:
        step.done = done
        task = session.get(ProjectTask, step.task_id)
        # Ticking a step means the mission has started (as on the web).
        if done and task and task.status == "todo":
            tools.update_project_task(session, task.id, {"status": "in_progress"})
    session.add(step)
    session.commit()
    session.refresh(step)
    return step


def order_steps(session: Session, task: ProjectTask, ids: list[int]) -> None:
    steps = list(session.exec(select(MissionStep).where(MissionStep.task_id == task.id).order_by(MissionStep.position, MissionStep.id)).all())
    by_id = {step.id: step for step in steps}
    ordered = [by_id[step_id] for step_id in dict.fromkeys(ids) if step_id in by_id]
    ordered += [step for step in steps if step not in ordered]
    for position, step in enumerate(ordered, start=1):
        if step.position != position:
            step.position = position
            session.add(step)
    session.commit()


# ---------------------------------------------------------------- "nothing scheduled"

def _studio_projects(session: Session) -> set[int]:
    placer = rooms.Placer(session)
    return {project.id for project in placer.projects.values() if placer.place(project)[0] == "studio"}


def studio_booked(session: Session, day: date, now: datetime, zone) -> bool:
    """Is any studio work booked for the rest of this day: a suggested or accepted block, or a project event?"""
    end = datetime.combine(day + timedelta(days=1), time.min, zone).astimezone(timezone.utc)
    start = max(now, datetime.combine(day, time.min, zone)).astimezone(timezone.utc)
    studio = _studio_projects(session)
    blocks = session.exec(select(ProposedBlock).where(ProposedBlock.status.in_(["proposed", "approved"]),
                                                      ProposedBlock.start_at < end, ProposedBlock.end_at > start)).all()
    if any(block.project_id in studio for block in blocks):
        return True
    classifier = schedule.Classifier(session)
    events = session.exec(select(CalendarEvent).where(CalendarEvent.start_at < end, CalendarEvent.end_at > start,
                                                      CalendarEvent.all_day.is_(False))).all()
    return any(classifier.project_id(event) in studio for event in events)


def nothing_scheduled(session: Session, now: datetime | None = None) -> dict | None:
    """On a creative day with nothing booked for the studio, suggest the next mission. Quiet otherwise."""
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    context = day_context.context(session, now)
    if context["quiet"] or context["day_type"]["key"] not in CREATIVE_DAYS:
        return None
    zone = day_context.zone_for(session)
    today = now.astimezone(zone).date()
    if studio_booked(session, today, now, zone):
        return None
    hero = quests.board(session, today).get("hero")
    if not hero or hero.get("quest_id") not in _studio_projects(session):
        return None
    try:
        free = schedule.Availability(session, now, today).free_minutes(today)
    except Exception:  # free-time maths is a nice-to-have on this card
        free = None
    step = hero.get("next_step")
    return {"title": "Nothing scheduled today", "quest": hero["quest_title"], "project_id": hero["quest_id"],
            "mission_id": hero["mission_id"], "mission": hero["title"], "next_step": step or "",
            "message": f"Why not work on {hero['quest_title']}? Next up: {step or hero['title']}.",
            "free_minutes": free}
