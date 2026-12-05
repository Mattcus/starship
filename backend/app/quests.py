"""Quests and missions: what Marcus is working towards, and the one thing to do next.

A quest is a project. Quests can sit inside other quests, as deep as needed. Missions (project tasks) are the only
things that get done, scheduled or picked as an objective; steps are an optional checklist inside a mission.
Active quests decide the objective on Today. With none active, every quest in progress counts.
"""
from collections import defaultdict
from datetime import date, datetime, timezone

from sqlmodel import Session, select

from . import crew_life, schedule
from .models import Goal, MissionStep, Project, ProjectTask, ReceivedIncome

PRIORITY = {"main": 4, "high": 3, "medium": 2, "low": 1}
FINISHED = {"done", "archived"}
WORKING = {"active", "blocked"}
DUE_SOON_DAYS = 14


class Log:
    """Every quest, mission and step, loaded once and walked in memory."""

    def __init__(self, session: Session):
        self.quests = {quest.id: quest for quest in session.exec(select(Project)).all()}
        self.children: dict[int | None, list[Project]] = defaultdict(list)
        for quest in sorted(self.quests.values(), key=lambda row: row.id):
            parent = quest.parent_id if quest.parent_id in self.quests else None
            self.children[parent].append(quest)
        self.missions: dict[int, list[ProjectTask]] = defaultdict(list)
        for task in session.exec(select(ProjectTask).order_by(ProjectTask.position, ProjectTask.id)).all():
            self.missions[task.project_id].append(task)
        self.steps: dict[int, list[MissionStep]] = defaultdict(list)
        for step in session.exec(select(MissionStep).order_by(MissionStep.position, MissionStep.id)).all():
            self.steps[step.task_id].append(step)

    def path(self, quest_id: int) -> list[Project]:
        """The quest and the quests above it, outermost first."""
        found, seen = [], set()
        quest = self.quests.get(quest_id)
        while quest and quest.id not in seen:
            seen.add(quest.id)
            found.insert(0, quest)
            quest = self.quests.get(quest.parent_id)
        return found

    def subtree(self, quest_id: int) -> list[Project]:
        found, queue, seen = [], [quest_id], set()
        while queue:
            current = queue.pop(0)
            if current in seen or current not in self.quests:
                continue
            seen.add(current)
            found.append(self.quests[current])
            queue.extend(child.id for child in self.children.get(current, []))
        return found

    def open_missions(self, quest_id: int) -> list[tuple[ProjectTask, Project]]:
        return [(task, quest) for quest in self.subtree(quest_id) if quest.status not in FINISHED
                for task in self.missions.get(quest.id, []) if task.status in {"todo", "in_progress"}]


def would_loop(log: Log, quest_id: int, parent_id: int | None) -> bool:
    return parent_id is not None and parent_id in {quest.id for quest in log.subtree(quest_id)}


def _score(task: ProjectTask, quest: Project, today: date, pinned: set[int]) -> float:
    days = (task.due_date - today).days if task.due_date else None
    urgency = 70 if days is not None and days <= 0 else max(0, 55 - days) if days is not None else 0
    return (1000 if task.id in pinned else 0) + urgency + PRIORITY.get(quest.priority, 1) * 8 + (12 if task.status == "in_progress" else 0)


def _detail(task: ProjectTask, quest: Project, steps: list[MissionStep], today: date) -> str:
    parts = []
    if task.kind == "ongoing":
        hours = task.logged_minutes / 60
        parts.append(f"Ongoing · {hours:.1f}h so far" if task.logged_minutes else "Ongoing · log each session")
    if steps:
        parts.append(f"{sum(step.done for step in steps)} of {len(steps)} steps done")
    if task.due_date:
        gap = (task.due_date - today).days
        parts.append("Overdue" if gap < 0 else "Due today" if gap == 0 else "Due tomorrow" if gap == 1 else f"Due {task.due_date:%a %-d %b}")
    return " · ".join(parts)


def objective(log: Log, quest_id: int, today: date) -> dict | None:
    """The next mission in this quest or anything inside it. Booked dates just happen, so they're never the objective."""
    root = log.quests.get(quest_id)
    if root is None:
        return None
    pinned = {quest.pinned_task_id for quest in log.subtree(quest_id) if quest.pinned_task_id}
    candidates = [(task, quest) for task, quest in log.open_missions(quest_id) if not schedule.is_fixed(task)]
    if not candidates:
        return None
    task, quest = max(candidates, key=lambda pair: (_score(pair[0], pair[1], today, pinned), -(pair[0].id or 0)))
    steps = log.steps.get(task.id, [])
    return {"mission_id": task.id, "title": task.title, "detail": _detail(task, quest, steps, today), "quest_id": quest.id,
            "quest_title": quest.title, "kind": task.kind or "one_off", "status": task.status, "pinned": task.id in pinned,
            "next_step": next((step.title for step in steps if not step.done), None),
            "score": _score(task, quest, today, pinned), "due_date": task.due_date.isoformat() if task.due_date else None}


def is_day_job(log: Log, quest: Project) -> bool:
    return any(row.is_day_job for row in log.path(quest.id))


def active_quests(log: Log) -> list[Project]:
    marked = [quest for quest in log.quests.values() if quest.quest_active and quest.status not in FINISHED and not is_day_job(log, quest)]
    # An active quest inside another active quest is already covered by its parent's objective.
    marked_ids = {quest.id for quest in marked}
    return [quest for quest in marked if not any(parent.id in marked_ids for parent in log.path(quest.id)[:-1])]


def board(session: Session, today: date | None = None) -> dict:
    """The objective for each active quest, and the single most important one across them."""
    today = today or crew_life.local_today(session)
    log = Log(session)
    active = active_quests(log)
    chosen = active or [quest for quest in log.children.get(None, []) if quest.status in WORKING and not quest.is_day_job]
    rows = []
    for quest in sorted(chosen, key=lambda row: (row.quest_type != "main", -PRIORITY.get(row.priority, 1), row.id)):
        rows.append({"quest_id": quest.id, "title": quest.title, "quest_type": quest.quest_type, "priority": quest.priority,
                     "objective": objective(log, quest.id, today)})
    with_objective = [row["objective"] for row in rows if row["objective"]]
    hero = max(with_objective, key=lambda row: row["score"]) if with_objective else None
    return {"has_active": bool(active), "quests": rows, "hero": hero}


def earned_cents(session: Session, log: Log, quest_id: int, monthly: bool, today: date) -> int:
    ids = [quest.id for quest in log.subtree(quest_id)]
    query = select(ReceivedIncome).where(ReceivedIncome.project_id.in_(ids))
    if monthly:
        query = query.where(ReceivedIncome.received_on >= today.replace(day=1))
    return sum(row.amount_cents for row in session.exec(query).all())


def summary(session: Session) -> list[dict]:
    """Every quest with what the quest log shows on its card."""
    today = crew_life.local_today(session)
    log = Log(session)
    active_ids = {quest.id for quest in active_quests(log)}
    rows = []
    for quest in log.quests.values():
        missions = [task for task in log.missions.get(quest.id, [])]
        inside = log.subtree(quest.id)
        all_missions = [task for row in inside for task in log.missions.get(row.id, [])]
        done = sum(task.status == "done" for task in all_missions)
        rows.append({
            **quest.model_dump(mode="json"),
            "active_here": quest.id in active_ids,
            "path": [{"id": row.id, "title": row.title} for row in log.path(quest.id)[:-1]],
            "sub_quests": [child.id for child in log.children.get(quest.id, [])],
            "missions_open": sum(task.status not in {"done"} for task in missions),
            "missions_total_inside": len(all_missions), "missions_done_inside": done,
            "progress_inside": round(done * 100 / len(all_missions)) if all_missions else quest.progress,
            "objective": objective(log, quest.id, today) if quest.status not in FINISHED else None,
            "earned_cents": earned_cents(session, log, quest.id, quest.target_period == "monthly", today) if quest.target_cents else None,
        })
    return sorted(rows, key=lambda row: (row["quest_type"] != "main", row["status"] in FINISHED, -PRIORITY.get(row["priority"], 1), row["id"]))


def day_job_missions(session: Session, today: date, limit: int = 3) -> list[dict]:
    """Open missions in the day job quest, most pressing first."""
    log = Log(session)
    rows = []
    for quest in log.quests.values():
        if not quest.is_day_job or quest.status in FINISHED:
            continue
        for queued in log.subtree(quest.id):
            for position, task in enumerate(log.missions.get(queued.id, [])):
                if task.status == "done" or schedule.is_fixed(task):
                    continue
                steps = log.steps.get(task.id, [])
                rows.append((_score(task, queued, today, set()) - position * 0.5, {
                    "mission_id": task.id, "title": task.title, "quest": queued.title, "quest_id": queued.id, "status": task.status,
                    "detail": _detail(task, queued, steps, today), "next_step": next((step.title for step in steps if not step.done), None)}))
    rows.sort(key=lambda pair: -pair[0])
    return [row for _, row in rows[:limit]]


def ensure_day_job_quest(session: Session) -> None:
    """Once: if a calendar is marked as the day job and no quest is, make one named after that calendar."""
    from .models import CalendarRole
    if session.exec(select(Project).where(Project.is_day_job.is_(True))).first() is not None:
        return
    role = session.exec(select(CalendarRole).where(CalendarRole.role == "day_job")).first()
    if role is None:
        return
    existing = session.exec(select(Project).where(Project.title.ilike(role.calendar_name))).first()
    quest = existing or Project(title=role.calendar_name[:160], status="active", quest_type="side", priority="medium", category="Day job",
                                description="Your day job. Add work tasks here as missions; they come up while you're at work.")
    quest.is_day_job = True
    session.add(quest)
    session.commit()


def migrate(session: Session) -> None:
    """Goals become main quests holding the projects that served them. Runs once per goal, at startup."""
    changed = False
    for goal in session.exec(select(Goal).where(Goal.quest_id.is_(None))).all():
        target = round(goal.target_value * 100) if goal.tracks == "monthly_income" and goal.target_value else None
        quest = Project(title=goal.title[:160], description=goal.why, quest_type="main", status="active" if goal.status == "active" else "done",
                        priority="high", deadline=goal.target_date, target_cents=target, target_period="monthly" if target else "total",
                        scope_status="open_ended", deadline_status="has_deadline" if goal.target_date else "no_deadline")
        session.add(quest)
        session.flush()
        for project in session.exec(select(Project).where(Project.goal_id == goal.id, Project.parent_id.is_(None), Project.id != quest.id)).all():
            project.parent_id = quest.id
            session.add(project)
        goal.quest_id = quest.id
        session.add(goal)
        changed = True
    # The first time quests exist, start with the work already marked important as active.
    if changed and not session.exec(select(Project).where(Project.quest_active.is_(True))).first():
        for project in session.exec(select(Project).where(Project.status == "active", Project.priority.in_(["main", "high"]), Project.quest_type == "side")).all():
            if not session.exec(select(ProjectTask.id).where(ProjectTask.project_id == project.id, ProjectTask.status.in_(["todo", "in_progress"]))).first():
                continue
            project.quest_active = True
            session.add(project)
    if changed:
        session.commit()


def log_session(session: Session, task: ProjectTask, minutes: int) -> ProjectTask:
    task.logged_minutes = (task.logged_minutes or 0) + minutes
    task.last_session_on = crew_life.local_today(session)
    if task.status == "todo":
        task.status = "in_progress"
    task.updated_at = datetime.now(timezone.utc)
    session.add(task)
    session.commit()
    session.refresh(task)
    return task


def next_missions(session: Session, today: date, skip: set[int] | None = None, limit: int = 4) -> list[dict]:
    """The missions most worth doing after the objective, across working quests, each with its quest.

    Active quests come first; within them the usual objective order applies (pinned, due soon, priority, under way).
    Missions in a quest's own order follow, so the list reads like the next few steps of real work.
    """
    log = Log(session)
    active_ids = {row.id for quest in active_quests(log) for row in log.subtree(quest.id)}
    pinned = {quest.pinned_task_id for quest in log.quests.values() if quest.pinned_task_id}
    rows = []
    for quest in log.quests.values():
        if quest.status not in WORKING or is_day_job(log, quest):
            continue
        for position, task in enumerate(log.missions.get(quest.id, [])):
            if task.status == "done" or schedule.is_fixed(task) or task.id in (skip or set()):
                continue
            score = _score(task, quest, today, pinned) + (40 if quest.id in active_ids else 0) - position * 0.5
            steps = log.steps.get(task.id, [])
            rows.append((score, {"mission_id": task.id, "title": task.title, "quest": quest.title, "quest_id": quest.id,
                                 "status": task.status, "detail": _detail(task, quest, steps, today),
                                 "steps_done": sum(step.done for step in steps), "steps_total": len(steps)}))
    rows.sort(key=lambda pair: -pair[0])
    # At most two from any one quest first, so the list shows the spread of what's on; then fill up if there's room.
    picked, per_quest = [], {}
    for _, row in rows:
        if per_quest.get(row["quest_id"], 0) < 2:
            picked.append(row)
            per_quest[row["quest_id"]] = per_quest.get(row["quest_id"], 0) + 1
    picked += [row for _, row in rows if row not in picked]
    return picked[:limit]
