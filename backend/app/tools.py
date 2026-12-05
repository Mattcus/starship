"""Shared typed data actions used by the API and future AI crew."""
from datetime import date, datetime, time, timedelta, timezone
import json
import os
import re
from typing import Optional, get_args
from zoneinfo import ZoneInfo

from sqlmodel import Session, select

from . import calendar_service
from .models import CalendarEvent, ChatMessage, ChatThread, Contact, CrewMember, Meeting, Memory, MissionStep, Nudge, Opportunity, ProactiveReview, Project, ProjectTask, ProposedBlock


def _sync_project_memory(session: Session, project: Project) -> None:
    """Maintain one generated current-state memory without replacing user memories."""
    source_key = f"project-sync:{project.id}"
    memory = session.exec(select(Memory).where(Memory.source_key == source_key)).first()
    if memory is None:
        memory = Memory(category="project_state", importance=3, project_id=project.id, source_key=source_key, content="")
    task_rows = list(session.exec(select(ProjectTask).where(ProjectTask.project_id == project.id)).all())
    completed_project = project.status.strip().lower() in {"done", "complete", "completed", "archived"}
    open_tasks = [task for task in task_rows if task.status.strip().lower() not in {"done", "complete", "completed"}]
    if completed_project:
        task_summary = "Project is marked completed; its task records are historical."
    elif not task_rows:
        task_summary = "No tracked tasks yet."
    elif open_tasks:
        task_summary = f"{len(open_tasks)} open of {len(task_rows)} tracked tasks. " + "; ".join(task.title for task in open_tasks[:8])
    else:
        task_summary = f"All {len(task_rows)} tracked tasks are complete."
    content = (
        f"Current project record for {project.title} (id {project.id}). Status: {project.status}. "
        f"Priority: {project.priority}. Progress: {project.progress}%. Deadline: {project.deadline or 'none'}. "
        f"Tracked tasks: {task_summary}"
        + (f" Current notes: {project.notes[:1200]}" if not completed_project and project.notes else "")
    )
    if memory.content == content:
        return
    memory.content = content
    memory.updated_at = datetime.now(timezone.utc)
    session.add(memory)


def sync_all_project_memories(session: Session) -> None:
    """Backfill and refresh generated project-state memories at startup."""
    for project in list_projects(session):
        _sync_project_memory(session, project)
    session.commit()


def _recalculate_progress(session: Session, project: Project) -> None:
    tasks = list(session.exec(select(ProjectTask).where(ProjectTask.project_id == project.id)).all())
    if tasks:
        contribution = sum(1 if task.status.strip().lower() in {"done", "complete", "completed"} else 0.5 if task.status.strip().lower() in {"in_progress", "in-progress"} else 0 for task in tasks)
        project.progress = round(contribution * 100 / len(tasks))
        project.updated_at = datetime.now(timezone.utc)
        session.add(project)
        _sync_project_memory(session, project)


def list_projects(session: Session) -> list[Project]:
    """Return projects ordered by most recently updated."""
    return list(session.exec(select(Project).order_by(Project.updated_at.desc())).all())


def _local_today(session: Session | None) -> date:
    if session is not None:
        from .crew_life import local_today
        return local_today(session)
    return datetime.now(timezone.utc).date()


def _deadline_label(deadline: date | None, today: date) -> str:
    if deadline is None:
        return "none"
    days = (deadline - today).days
    when = ("today" if days == 0 else "tomorrow" if days == 1 else f"in {days} days" if days > 0
            else f"{-days} days ago")
    return f"{deadline:%a %d %b %Y} ({when})"


def project_context(projects: list[Project], session: Session | None = None) -> str:
    """Format the live project records for model context, excluding stale legacy sections."""
    if not projects:
        return "No projects are currently stored in Starship."
    entries = []
    grouped = tasks_by_project(session) if session is not None else {}
    today = _local_today(session)
    for project in projects:
        status = project.status.strip().lower()
        tasks = grouped.get(project.id, [])
        focus = ""
        if project.priority == "main":
            focus = (f" MAIN FOCUS{' from ' + project.focus_from.isoformat() if project.focus_from else ''}{' until ' + project.focus_until.isoformat() if project.focus_until else ''}: "
                     + ("nothing else should be suggested during it." if project.focus_all_in else "it takes most of his time, so keep other work small and fit it around it."))
        lines = [
            f"- {project.title} (id {project.id}):{focus} status={project.status}; priority={project.priority}; progress={project.progress}%; deadline={_deadline_label(project.deadline, today)}; updated={project.updated_at:%Y-%m-%d}"
        ]
        if status in {"done", "completed", "complete"}:
            lines.append("  Current state: completed. Treat as having no open work; do not revive tasks from old chat, imported memories, descriptions, or notes unless Marcus explicitly reopens it.")
        else:
            if project.description.strip():
                lines.append(f"  Overview: {project.description.strip()[:500]}")
            notes = re.split(r"(?im)^\s*(?:Previous notes|Legacy decisions)\s*:", project.notes or "", maxsplit=1)[0].strip()
            if notes:
                lines.append(f"  Current notes: {notes[:1200]}")
        if tasks and status not in {"done", "completed", "complete", "archived"}:
            from . import schedule
            fixed = [task for task in tasks if schedule.is_fixed(task) and task.status != "done"]
            work = [task for task in tasks if not schedule.is_fixed(task)]
            if work:
                lines.append("  Tracked tasks: " + "; ".join(f"{task.title} [{task.status}] (task id {task.id})" for task in work[:12]))
            if fixed:
                lines.append("  Fixed dates (already booked; they need no prep, script review or planning time unless Marcus asks): "
                             + "; ".join(f"{task.title} ({task.due_date or 'date not entered'}{' ' + task.start_time if task.start_time else ''})" for task in fixed[:14]))
        entries.append("\n".join(lines))
    return "\n".join(entries)


def get_project(session: Session, project_id: int) -> Optional[Project]:
    """Find a project by its identifier."""
    return session.get(Project, project_id)


def create_project(session: Session, project: Project) -> Project:
    """Create a project and return the persisted record."""
    # SQLModel accepts date strings when constructing a table model, but the
    # SQLite date binder requires an actual ``date`` instance at commit time.
    # Chat proposals carry dates as ISO strings, so normalize them here for
    # both chat approvals and any other callers of this shared action.
    for key in ("deadline", "focus_from", "focus_until", "expected_income_on"):
        value = getattr(project, key)
        if isinstance(value, str):
            setattr(project, key, date.fromisoformat(value) if value else None)
    project.updated_at = datetime.now(timezone.utc)
    session.add(project)
    session.commit()
    session.refresh(project)
    _sync_project_memory(session, project)
    session.commit()
    session.refresh(project)
    return project


def create_project_with_tasks(session: Session, project: Project, initial_tasks: list[dict]) -> Project:
    """Persist a proposed project and its explicitly supplied tasks together."""
    if isinstance(project.deadline, str):
        project.deadline = date.fromisoformat(project.deadline) if project.deadline else None
    project.updated_at = datetime.now(timezone.utc)
    session.add(project)
    session.flush()
    for item in initial_tasks:
        title = str(item.get("title", "")).strip()
        if not title:
            continue
        due_date = item.get("due_date")
        if isinstance(due_date, str):
            due_date = date.fromisoformat(due_date) if due_date else None
        session.add(ProjectTask(
            project_id=int(project.id), title=title,
            section=str(item.get("section", "")),
            description=str(item.get("description", "")),
            estimate_minutes=item.get("estimate_minutes"), due_date=due_date,
            source="user",
        ))
    _sync_project_memory(session, project)
    session.commit()
    session.refresh(project)
    return project


def update_project(session: Session, project_id: int, changes: dict) -> Optional[Project]:
    """Update fields on a project, returning None when it does not exist."""
    project = session.get(Project, project_id)
    if project is None:
        return None
    for key, value in changes.items():
        if key in Project.model_fields and key not in {"id", "created_at"}:
            if key in {"deadline", "focus_from", "focus_until", "expected_income_on"} and isinstance(value, str):
                value = date.fromisoformat(value) if value else None
            setattr(project, key, value)
    project.updated_at = datetime.now(timezone.utc)
    session.add(project)
    session.commit()
    session.refresh(project)
    _sync_project_memory(session, project)
    session.commit()
    session.refresh(project)
    return project


def delete_project(session: Session, project_id: int) -> bool:
    """Delete a project, returning whether a record was removed."""
    project = session.get(Project, project_id)
    if project is None:
        return False
    # Sub-quests move up a level rather than disappearing with their parent.
    for child in session.exec(select(Project).where(Project.parent_id == project_id)).all():
        child.parent_id = project.parent_id
        session.add(child)
    for task in session.exec(select(ProjectTask).where(ProjectTask.project_id == project_id)).all():
        for block in session.exec(select(ProposedBlock).where(ProposedBlock.task_id == task.id)).all():
            block.task_id = None
            session.add(block)
        for step in session.exec(select(MissionStep).where(MissionStep.task_id == task.id)).all():
            session.delete(step)
        session.delete(task)
    for block in session.exec(select(ProposedBlock).where(ProposedBlock.project_id == project_id)).all():
        block.project_id = None
        session.add(block)
    for opportunity in session.exec(select(Opportunity).where(Opportunity.project_id == project_id)).all():
        opportunity.project_id = None
        session.add(opportunity)
    for memory in session.exec(select(Memory).where(Memory.project_id == project_id)).all():
        if memory.source_key == f"project-sync:{project_id}":
            session.delete(memory)
        else:
            memory.project_id = None
            session.add(memory)
    session.delete(project)
    session.commit()
    return True


def tasks_by_project(session: Session) -> dict[int, list[ProjectTask]]:
    """Load every task in one query, grouped by project, in display order."""
    grouped: dict[int, list[ProjectTask]] = {}
    for task in session.exec(select(ProjectTask).order_by(ProjectTask.position, ProjectTask.created_at, ProjectTask.id)).all():
        grouped.setdefault(task.project_id, []).append(task)
    return grouped


def all_task_titles(session: Session) -> list[str]:
    return list(session.exec(select(ProjectTask.title)).all())


def list_project_tasks(session: Session, project_id: int) -> list[ProjectTask]:
    return list(session.exec(select(ProjectTask).where(ProjectTask.project_id == project_id).order_by(ProjectTask.position, ProjectTask.created_at, ProjectTask.id)).all())


def list_calendar_events(session: Session, start_date: str, end_date: str) -> list[CalendarEvent]:
    """Read cached events for an inclusive local-calendar date range."""
    first = date.fromisoformat(start_date)
    last = date.fromisoformat(end_date)
    if last < first:
        raise ValueError("The calendar end date must be on or after the start date.")
    timezone_name = os.getenv("APP_TIMEZONE", "Australia/Melbourne")
    tz = ZoneInfo(timezone_name)
    start = datetime.combine(first, time.min, tzinfo=tz).astimezone(timezone.utc)
    end = datetime.combine(last + timedelta(days=1), time.min, tzinfo=tz).astimezone(timezone.utc)
    return list(session.exec(select(CalendarEvent).where(
        CalendarEvent.start_at < end, CalendarEvent.end_at > start
    ).order_by(CalendarEvent.start_at).limit(100)).all())


def create_project_task(session: Session, project_id: int, task: ProjectTask, *, source: str = "user") -> ProjectTask:
    project = get_project(session, project_id)
    if project is None:
        raise ValueError("Project not found")
    task.id = None
    task.project_id = project_id
    task.source = source
    # Once Marcus has put the missions in order, a new one joins at the end rather than jumping to the top.
    last = session.exec(select(ProjectTask.position).where(ProjectTask.project_id == project_id)
                        .order_by(ProjectTask.position.desc())).first()
    task.position = (last or 0) + 1 if last else 0
    task.updated_at = datetime.now(timezone.utc)
    session.add(task)
    session.commit()
    session.refresh(task)
    _recalculate_progress(session, project)
    _sync_project_memory(session, project)
    session.commit()
    session.refresh(task)
    return task


def update_project_task(session: Session, task_id: int, changes: dict) -> Optional[ProjectTask]:
    task = session.get(ProjectTask, task_id)
    if task is None:
        return None
    for key, value in changes.items():
        if key in {"title", "section", "description", "status", "estimate_minutes", "due_date", "kind", "start_time"}:
            if key == "due_date" and isinstance(value, str):
                value = date.fromisoformat(value) if value else None
            setattr(task, key, value)
    task.updated_at = datetime.now(timezone.utc)
    session.add(task)
    project = get_project(session, task.project_id)
    if project:
        _recalculate_progress(session, project)
        _sync_project_memory(session, project)
    session.commit()
    session.refresh(task)
    return task


def delete_project_task(session: Session, task_id: int) -> bool:
    task = session.get(ProjectTask, task_id)
    if task is None:
        return False
    project = get_project(session, task.project_id)
    for step in session.exec(select(MissionStep).where(MissionStep.task_id == task_id)).all():
        session.delete(step)
    for block in session.exec(select(ProposedBlock).where(ProposedBlock.task_id == task_id)).all():
        block.task_id = None
        session.add(block)
    session.delete(task)
    session.flush()
    if project:
        _recalculate_progress(session, project)
        _sync_project_memory(session, project)
    session.commit()
    return True


def propose_calendar_block(session: Session, *, title: str, start_at: datetime, end_at: datetime, reason: str = "", project_id: int | None = None, task_id: int | None = None, created_by: str = "crew") -> ProposedBlock:
    """Create an approval-gated work block, rejecting known calendar conflicts."""
    if end_at <= start_at:
        raise ValueError("A work block must end after it starts")
    if project_id is not None and get_project(session, project_id) is None:
        raise ValueError("The linked project was not found")
    if task_id is not None:
        task = session.get(ProjectTask, task_id)
        if task is None or project_id != task.project_id:
            raise ValueError("The linked task was not found in that project")
    event = session.exec(select(CalendarEvent).where(CalendarEvent.start_at < end_at, CalendarEvent.end_at > start_at,
                                                     calendar_service.busy_event_clause())).first()
    if event:
        raise ValueError(f"The proposed time conflicts with {event.title}")
    block = session.exec(select(ProposedBlock).where(ProposedBlock.status.in_(["proposed", "approved"]), ProposedBlock.start_at < end_at, ProposedBlock.end_at > start_at)).first()
    if block:
        raise ValueError(f"The proposed time conflicts with work block '{block.title}'")
    proposal = ProposedBlock(title=title.strip(), start_at=start_at, end_at=end_at, reason=reason, project_id=project_id, task_id=task_id, created_by=created_by)
    session.add(proposal)
    session.commit()
    session.refresh(proposal)
    return proposal


def list_crew(session: Session) -> list[CrewMember]:
    """Return crew members alphabetically."""
    return list(session.exec(select(CrewMember).order_by(CrewMember.name)).all())


def list_contacts(session: Session, query: str = "") -> list[Contact]:
    """Search contacts by name, organisation, role, or email."""
    statement = select(Contact).order_by(Contact.name)
    if query.strip():
        match = f"%{query.strip()}%"
        statement = statement.where((Contact.name.ilike(match)) | (Contact.organisation.ilike(match)) | (Contact.role.ilike(match)) | (Contact.email.ilike(match)))
    return list(session.exec(statement).all())


def _real_date(model, key: str, value):
    """JSON carries dates as strings, but the SQLite binders only accept date objects."""
    if not isinstance(value, str):
        return value
    annotation = model.model_fields[key].annotation
    types = get_args(annotation) or (annotation,)
    if datetime in types:
        if not value:
            return None
        parsed = datetime.fromisoformat(value)
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    if date in types:
        return date.fromisoformat(value) if value else None
    return value


def _real_dates(record) -> None:
    for key in type(record).model_fields:
        setattr(record, key, _real_date(type(record), key, getattr(record, key)))


def create_contact(session: Session, contact: Contact) -> Contact:
    """Save a contact record."""
    _real_dates(contact)
    contact.id = None
    contact.name = contact.name.strip()
    contact.updated_at = datetime.now(timezone.utc)
    session.add(contact)
    session.commit()
    session.refresh(contact)
    return contact


def update_contact(session: Session, contact_id: int, changes: dict) -> Optional[Contact]:
    """Update editable contact fields."""
    contact = session.get(Contact, contact_id)
    if contact is None:
        return None
    for key, value in changes.items():
        if key in Contact.model_fields and key not in {"id", "created_at", "updated_at"}:
            setattr(contact, key, _real_date(Contact, key, value))
    contact.updated_at = datetime.now(timezone.utc)
    session.add(contact)
    session.commit()
    session.refresh(contact)
    return contact


def delete_contact(session: Session, contact_id: int) -> bool:
    """Remove a contact while preserving linked opportunities."""
    contact = session.get(Contact, contact_id)
    if contact is None:
        return False
    for opportunity in session.exec(select(Opportunity).where(Opportunity.contact_id == contact_id)).all():
        opportunity.contact_id = None
        session.add(opportunity)
    session.delete(contact)
    session.commit()
    return True


def list_opportunities(session: Session, query: str = "") -> list[Opportunity]:
    """Return opportunities, optionally matching title, description, or type."""
    statement = select(Opportunity).order_by(Opportunity.updated_at.desc())
    if query.strip():
        match = f"%{query.strip()}%"
        statement = statement.where((Opportunity.title.ilike(match)) | (Opportunity.description.ilike(match)) | (Opportunity.opportunity_type.ilike(match)))
    return list(session.exec(statement).all())


def opportunity_context(session: Session) -> str:
    """Format current contact and opportunity records for crew context."""
    opportunities = list_opportunities(session)
    contacts = {contact.id: contact for contact in list_contacts(session)}
    open_rows = []
    for item in opportunities:
        contact = contacts.get(item.contact_id)
        if item.pipeline_stage in {"closed", "declined", "archived"}:
            continue
        open_rows.append(
            f"- {item.title} (id {item.id}): {item.opportunity_type}, stage={item.pipeline_stage}, fit={item.fit_score or 'not rated'}, deadline={item.deadline or 'none'}"
            + (f", contact={contact.name}" if contact else "")
            + (f". Fit: {item.fit_rationale[:300]}" if item.fit_rationale else "")
        )
    contact_rows = [f"- {item.name}: {item.role or item.contact_type}; {item.organisation or 'no organisation'}; last contact {item.last_contacted or 'not recorded'}" for item in contacts.values()]
    return "Open opportunities:\n" + ("\n".join(open_rows) or "None currently recorded.") + "\nContacts:\n" + ("\n".join(contact_rows[:40]) or "None currently recorded.")


def opportunity_brief(item: Opportunity) -> dict:
    """The few fields the crew needs about an opportunity, without the full record."""
    return {"id": item.id, "title": item.title, "organisation": item.organisation, "type": item.opportunity_type,
            "stage": item.pipeline_stage, "fit": item.opportunity_fit_score if item.opportunity_fit_score is not None else item.fit_score,
            "deadline": item.deadline.isoformat() if item.deadline else None, "recommended_by": item.recommended_by,
            "next_action": item.recommended_next_action[:200]}


def create_opportunity(session: Session, opportunity: Opportunity) -> Opportunity:
    """Save an opportunity."""
    _real_dates(opportunity)
    opportunity.id = None
    opportunity.title = opportunity.title.strip()
    opportunity.updated_at = datetime.now(timezone.utc)
    session.add(opportunity)
    session.commit()
    session.refresh(opportunity)
    return opportunity


def update_opportunity(session: Session, opportunity_id: int, changes: dict) -> Optional[Opportunity]:
    """Update editable opportunity fields."""
    opportunity = session.get(Opportunity, opportunity_id)
    if opportunity is None:
        return None
    for key, value in changes.items():
        if key in Opportunity.model_fields and key not in {"id", "created_at", "updated_at"}:
            setattr(opportunity, key, _real_date(Opportunity, key, value))
    opportunity.updated_at = datetime.now(timezone.utc)
    session.add(opportunity)
    session.commit()
    session.refresh(opportunity)
    return opportunity


def delete_opportunity(session: Session, opportunity_id: int) -> bool:
    """Remove an opportunity from the pipeline."""
    opportunity = session.get(Opportunity, opportunity_id)
    if opportunity is None:
        return False
    session.delete(opportunity)
    session.commit()
    return True


def get_crew_member(session: Session, member_id: int) -> Optional[CrewMember]:
    """Find a crew member by identifier."""
    return session.get(CrewMember, member_id)


# Brand-derived identity colours; the first three are the founding crew's.
CREW_COLORS = ["#FF8A24", "#F4C92E", "#8FB3B2", "#ACA0C3", "#9DB39E", "#8DB4D9", "#F0907F", "#F3F0E9"]
_DEFAULT_COLORS = {"eleanor": "#FF8A24", "clara": "#F4C92E", "maya": "#8FB3B2"}
HEX_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")


def next_crew_color(session: Session, name: str = "") -> str:
    if name.casefold() in _DEFAULT_COLORS:
        return _DEFAULT_COLORS[name.casefold()]
    used = {member.color.upper() for member in session.exec(select(CrewMember)).all() if member.color}
    return next((color for color in CREW_COLORS if color not in used), CREW_COLORS[len(used) % len(CREW_COLORS)])


def ensure_crew_colors(session: Session) -> None:
    """Give every crew member an identity colour the first time Starship sees them."""
    changed = False
    for member in session.exec(select(CrewMember).order_by(CrewMember.id)).all():
        if not HEX_COLOR.match(member.color or ""):
            member.color = next_crew_color(session, member.name)
            session.add(member)
            session.flush()
            changed = True
    if changed:
        session.commit()


def create_crew_member(session: Session, member: CrewMember) -> CrewMember:
    """Create a crew member."""
    if not HEX_COLOR.match(member.color or ""):
        member.color = next_crew_color(session, member.name)
    member.updated_at = datetime.now(timezone.utc)
    session.add(member)
    session.commit()
    session.refresh(member)
    return member


def update_crew_member(session: Session, member_id: int, changes: dict) -> Optional[CrewMember]:
    """Update crew member fields; return None when not found."""
    member = session.get(CrewMember, member_id)
    if member is None:
        return None
    for key, value in changes.items():
        if key in CrewMember.model_fields and key not in {"id", "created_at"}:
            setattr(member, key, value)
    member.updated_at = datetime.now(timezone.utc)
    session.add(member)
    session.commit()
    session.refresh(member)
    return member


def delete_crew_member(session: Session, member_id: int) -> bool:
    """Delete a crew member with their private chat, so a reused id starts clean."""
    member = session.get(CrewMember, member_id)
    if member is None:
        return False
    for thread in session.exec(select(ChatThread).where(ChatThread.member_id == member_id)).all():
        for message in session.exec(select(ChatMessage).where(ChatMessage.thread_id == thread.id)).all():
            session.delete(message)
        session.delete(thread)
    for review in session.exec(select(ProactiveReview).where(ProactiveReview.crew_member_id == member_id)).all():
        session.delete(review)
    for nudge in session.exec(select(Nudge).where(Nudge.crew_member_id == member_id)).all():
        nudge.crew_member_id = None
        session.add(nudge)
    for meeting in session.exec(select(Meeting)).all():
        attendees = json.loads(meeting.attendee_ids or "[]")
        if member_id in attendees:
            meeting.attendee_ids = json.dumps([item for item in attendees if item != member_id])
            session.add(meeting)
    session.flush()
    session.delete(member)
    session.commit()
    return True
