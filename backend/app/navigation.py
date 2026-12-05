"""Navigation for the iPhone app: the calendar by day, week or month, ghost blocks and event detail.

Rules only (core principle 1). Events and proposed work blocks come from the database; day types and
segments come from the context engine, so the day view can shade work, commute and evening.
Ghost blocks are ProposedBlock rows still "proposed". Approved blocks already show as calendar events
(remember_created_event copies them in), so they are not listed twice.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone

from sqlmodel import Session, select

from . import calendar_service, day_context, rooms, schedule
from .models import CalendarEvent, CalendarSyncStatus, Project, ProjectTask, ProposedBlock

MAX_DAYS = 42
SEGMENT_DAYS = 7  # shading is only drawn on the day and week views


def _iso(value: datetime) -> str:
    return schedule.aware(value).astimezone(timezone.utc).isoformat()


class Agenda:
    """Shared lookups for one request: projects, the event classifier and room placement."""

    def __init__(self, session: Session):
        self.session = session
        self.zone = day_context.zone_for(session)
        self.classifier = schedule.Classifier(session)
        self.placer = rooms.Placer(session)

    def project_for(self, event: CalendarEvent) -> Project | None:
        project_id = self.classifier.project_id(event)
        return self.classifier.projects.get(project_id) if project_id else None

    def event_json(self, event: CalendarEvent) -> dict:
        project = self.project_for(event)
        room, track = self.placer.project(project) if project else self.placer.place(event)
        role = self.classifier.role(event)
        if role == "day_job":
            track = "day_job"
        return {"id": event.id, "title": event.title, "start_at": _iso(event.start_at), "end_at": _iso(event.end_at),
                "all_day": event.all_day, "calendar": event.calendar_name, "color": event.calendar_color or "",
                "role": role, "room": room, "track": track, "project_id": project.id if project else None,
                "project": project.title if project else "", "important": self.classifier.important(event)}

    def block_json(self, block: ProposedBlock) -> dict:
        project = self.classifier.projects.get(block.project_id) if block.project_id else None
        room, track = self.placer.project(project) if project else ("studio", "creative")
        return {"id": block.id, "title": block.title, "start_at": _iso(block.start_at), "end_at": _iso(block.end_at),
                "status": block.status, "reason": block.reason, "created_by": block.created_by,
                "project_id": block.project_id, "project": project.title if project else "", "task_id": block.task_id,
                "room": room, "track": track}


def _local_bounds(zone, first: date, days: int) -> tuple[datetime, datetime]:
    start = datetime.combine(first, time.min, zone)
    return start, datetime.combine(first + timedelta(days=days), time.min, zone)


def agenda(session: Session, first: date, days: int = 7) -> dict:
    days = max(1, min(MAX_DAYS, days))
    view = Agenda(session)
    start, end = _local_bounds(view.zone, first, days)
    utc_start, utc_end = start.astimezone(timezone.utc), end.astimezone(timezone.utc)
    events = list(session.exec(select(CalendarEvent).where(CalendarEvent.start_at < utc_end, CalendarEvent.end_at > utc_start)
                               .order_by(CalendarEvent.start_at)).all())
    blocks = list(session.exec(select(ProposedBlock).where(ProposedBlock.status == "proposed", ProposedBlock.start_at < utc_end,
                                                           ProposedBlock.end_at > utc_start).order_by(ProposedBlock.start_at)).all())
    out = []
    for offset in range(days):
        day = first + timedelta(days=offset)
        day_start, day_end = _local_bounds(view.zone, day, 1)
        info = day_context.Day(session, day, view.zone, view.classifier)

        def inside(row) -> bool:
            return schedule.aware(row.start_at) < day_end and schedule.aware(row.end_at) > day_start

        out.append({
            "date": day.isoformat(),
            "day_type": {"key": info.key, "label": day_context.DAY_TYPES.get(info.key, info.key), "reason": info.reason},
            "segments": [day_context._segment_json(row) for row in info.segments] if days <= SEGMENT_DAYS else [],
            "events": [view.event_json(event) for event in events if inside(event)],
            "blocks": [view.block_json(block) for block in blocks if inside(block)],
        })
    sync = session.get(CalendarSyncStatus, 1)
    waiting = session.exec(select(ProposedBlock).where(ProposedBlock.status == "proposed",
                                                       ProposedBlock.end_at > datetime.now(timezone.utc))).all()
    return {"start": first.isoformat(), "days": out, "ghosts_waiting": len(waiting),
            "calendar": {"configured": calendar_service.configured(), "last_synced_at": _iso(sync.synced_at) if sync else None}}


def prep_notes(session: Session, event: CalendarEvent, view: Agenda) -> list[str]:
    """What's worth knowing before this event, from what Starship already holds."""
    notes: list[str] = []
    if view.classifier.important(event):
        notes.append("You marked this as worth preparing for.")
    project = view.project_for(event)
    if project:
        tasks = list(session.exec(select(ProjectTask).where(ProjectTask.project_id == project.id, ProjectTask.status != "done")
                                  .order_by(ProjectTask.due_date.is_(None), ProjectTask.due_date, ProjectTask.id).limit(3)).all())
        if tasks:
            notes.append(f"Next for {project.title}: " + ", ".join(task.title for task in tasks) + ".")
        if project.deadline:
            notes.append(f"{project.title} is due {project.deadline:%a %-d %b}.")
    description = (event.description or "").strip()
    if description:
        notes.append(description[:600])
    return notes


def event_detail(session: Session, event: CalendarEvent) -> dict:
    view = Agenda(session)
    return {**view.event_json(event), "description": event.description or "", "prep": prep_notes(session, event, view)}


def move_block(session: Session, block: ProposedBlock, start_at: datetime) -> ProposedBlock:
    """Slide a ghost block to a new start, keeping its length. The caller checks for clashes first."""
    length = schedule.aware(block.end_at) - schedule.aware(block.start_at)
    block.start_at = start_at.astimezone(timezone.utc)
    block.end_at = block.start_at + length
    block.updated_at = datetime.now(timezone.utc)
    session.add(block)
    session.commit()
    session.refresh(block)
    return block
