"""Build and archive a trustworthy daily Starship briefing."""
import json
import logging
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlmodel import Session, select

from . import ai, calendar_service, tools
from .models import CalendarEvent, CrewMember, DailyBriefing, Opportunity, Project, ProjectTask, NotificationSettings

log = logging.getLogger(__name__)


def _settings(session: Session) -> NotificationSettings:
    return session.get(NotificationSettings, 1) or NotificationSettings()


def _date_window(day, timezone_name: str):
    zone = ZoneInfo(timezone_name)
    start = datetime.combine(day, time.min, zone).astimezone(timezone.utc)
    end = datetime.combine(day + timedelta(days=8), time.min, zone).astimezone(timezone.utc)
    return start, end


OPEN_OPPORTUNITY_STAGES = ("new", "interested", "drafting", "follow_up")


def opportunity_priority(item: Opportunity, day) -> int:
    """How pressing an open opportunity is today: fit, plus urgency as its deadline nears."""
    fit = item.opportunity_fit_score
    if fit is None:
        return item.action_priority_score
    days = (item.deadline - day).days if item.deadline else None
    urgency = 25 if days is not None and 0 <= days <= 3 else 18 if days is not None and 0 <= days <= 7 else 10 if days is not None and 0 <= days <= 14 else 0
    return min(100, round(fit * 0.75 + urgency))


def _snapshot(session: Session, day, timezone_name: str) -> dict:
    projects = tools.list_projects(session)
    project_rows = []
    grouped = tools.tasks_by_project(session)
    for project in projects:
        tasks = grouped.get(project.id, [])
        done = [task for task in tasks if task.status in {"done", "completed"}]
        open_tasks = [task for task in tasks if task.status not in {"done", "completed"}]
        overdue = [task for task in open_tasks if task.due_date and task.due_date < day]
        next_task = min((task for task in open_tasks if not task.due_date or task.due_date >= day),
                        key=lambda task: task.due_date or day, default=None)
        if project.status.lower() not in {"done", "complete", "completed", "archived"}:
            project_rows.append({
                "id": project.id, "title": project.title, "status": project.status,
                "priority": project.priority, "progress": project.progress,
                "deadline": project.deadline.isoformat() if project.deadline else None,
                "task_count": len(tasks), "completed_tasks": len(done),
                "overdue_tasks": [{"id": t.id, "title": t.title, "due_date": t.due_date.isoformat()} for t in overdue],
                "next_task": ({"id": next_task.id, "title": next_task.title,
                               "due_date": next_task.due_date.isoformat() if next_task.due_date else None}
                              if next_task else None),
            })
    start, end = _date_window(day, timezone_name)
    events = list(session.exec(select(CalendarEvent).where(
        CalendarEvent.start_at >= start, CalendarEvent.start_at < end
    ).order_by(CalendarEvent.start_at)).all())
    open_opportunities = list(session.exec(select(Opportunity).where(
        Opportunity.pipeline_stage.in_(["new", "interested", "drafting", "follow_up"])
    )).all())
    expired_opportunities = [item for item in open_opportunities if item.deadline and item.deadline < day]
    opportunities = [item for item in open_opportunities if not item.deadline or item.deadline >= day]
    def priority(item):
        return opportunity_priority(item, day)
    opportunities.sort(key=lambda item: (priority(item), item.opportunity_fit_score or 0), reverse=True)
    new_opportunities = sum(1 for item in opportunities if item.pipeline_stage == "new")
    opportunities = opportunities[:12]
    latest_sync = max((event.synced_at for event in events), default=None)
    return {
        "date": day.isoformat(), "timezone": timezone_name,
        "projects": project_rows,
        "events": [{"id": e.id, "title": e.title, "calendar": e.calendar_name,
                    **calendar_service.event_time_fields(e.start_at, e.end_at, all_day=e.all_day),
                    "calendar_color": e.calendar_color} for e in events],
        "calendar_synced_at": latest_sync.isoformat() if latest_sync else None,
        "expired_opportunities": len(expired_opportunities),
        "new_opportunities": new_opportunities,
        "opportunities": [{"id": o.id, "title": o.title, "type": o.opportunity_type,
                           "stage": o.pipeline_stage, "fit_score": o.opportunity_fit_score,
                           "is_new": o.pipeline_stage == "new",
                           "action_priority_score": priority(o),
                           "deadline": o.deadline.isoformat() if o.deadline else None,
                           "event_date": o.event_date.isoformat() if o.event_date else None,
                           "source_url": o.source_url, "next_action": o.recommended_next_action}
                          for o in opportunities],
    }


def _parse_notes(text: str, active: list[CrewMember]) -> list[dict]:
    value = text.strip()
    if value.startswith("```"):
        value = value.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    try:
        data = json.loads(value)
    except json.JSONDecodeError:
        begin, end = value.find("{"), value.rfind("}")
        if begin < 0 or end <= begin:
            return []
        try:
            data = json.loads(value[begin:end + 1])
        except json.JSONDecodeError:
            return []
    known = {member.name.casefold(): member for member in active}
    notes = []
    for item in data.get("crew_notes", [])[:2] if isinstance(data, dict) else []:
        if not isinstance(item, dict):
            continue
        member = known.get(str(item.get("speaker", "")).casefold())
        message = str(item.get("message", "")).strip()[:500]
        if member and message:
            notes.append({"speaker": member.name, "role": member.role, "message": message})
    return notes


async def create_daily_briefing(session: Session, day=None, force: bool = False, include_notes: bool = True) -> DailyBriefing:
    """Create today's briefing once, or refresh its current data on request.

    With include_notes=False the record-based briefing is saved immediately and
    crew notes are left for a later background pass, so no page waits on a model.
    """
    from datetime import date

    settings = _settings(session)
    try:
        now_local = datetime.now(ZoneInfo(settings.timezone))
    except Exception:
        settings.timezone = "Australia/Melbourne"
        now_local = datetime.now(ZoneInfo(settings.timezone))
    day = day or now_local.date()
    date_key = day.isoformat()
    row = session.exec(select(DailyBriefing).where(DailyBriefing.date_key == date_key)).first()
    if row is not None and not force:
        return row
    previous_notes = []
    if row is not None:
        try:
            previous_notes = json.loads(row.content).get("crew_notes") or []
        except (TypeError, json.JSONDecodeError):
            previous_notes = []

    snapshot = _snapshot(session, day, settings.timezone)
    active = list(session.exec(select(CrewMember).where(CrewMember.active.is_(True)).order_by(CrewMember.id)).all())
    notes = previous_notes
    if active and include_notes:
        member = active[0]
        system = (
            f"You are preparing the daily Flammington Starship briefing for {day.isoformat()} ({settings.timezone}). "
            "Use only the current data snapshot. Calendar, project, task, and opportunity records are authoritative; "
            "never reuse old chat or memory claims. Distinguish upcoming from passed dates. Return JSON only with "
            "a crew_notes array containing one or two short, useful comments from the named crew roster. Provide at "
            "least one grounded, low-pressure observation or suggestion even when nothing is urgent. Make each "
            "comment specific, grounded in this snapshot, and in that person's role and voice. Comments can be a "
            "practical next step, a creative prompt tied to active work, or a gentle workload observation supported "
            "by the actual schedule. Do not invent workload, completion, deadlines, or opportunities. Return an empty "
            "array only if there is no active crew member. Roster: " + "; ".join(
                f"{person.name} ({person.role}; {person.personality or 'warm and practical'})" for person in active
            )
        )
        try:
            response = await ai.complete(member, [
                {"role": "system", "content": system + "\n\nCURRENT DATA:\n" + json.dumps(snapshot, ensure_ascii=False)},
                {"role": "user", "content": "Prepare only the crew comments for today's briefing."},
            ], tool_schemas=[])
            notes = _parse_notes(response.text, active)
        except Exception as exc:
            log.info("Daily briefing crew notes unavailable (%s)", type(exc).__name__)

    content = {**snapshot, "crew_notes": notes,
               "summary": _summary(snapshot),
               "notes_pending": bool(active) and not include_notes and not notes,
               "generated_at": datetime.now(timezone.utc).isoformat(),
               "calendar_status": "synced" if snapshot["calendar_synced_at"] else "no_synced_events_in_window"}
    encoded = json.dumps(content, ensure_ascii=False)
    if row is None:
        row = DailyBriefing(date_key=date_key, timezone=settings.timezone, content=encoded)
    else:
        row.timezone = settings.timezone
        row.content = encoded
        row.updated_at = datetime.now(timezone.utc)
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def notes_pending(row: DailyBriefing) -> bool:
    try:
        return bool(json.loads(row.content).get("notes_pending"))
    except (TypeError, json.JSONDecodeError):
        return False


async def complete_pending_notes(day=None, regenerate: bool = False) -> None:
    """Background pass: add (or, on refresh, rewrite) crew notes for a saved briefing."""
    from .db import engine
    with Session(engine) as session:
        settings = _settings(session)
        day = day or datetime.now(ZoneInfo(settings.timezone)).date()
        row = session.exec(select(DailyBriefing).where(DailyBriefing.date_key == day.isoformat())).first()
        if row is not None and (regenerate or notes_pending(row)):
            await create_daily_briefing(session, day=day, force=True)


def _summary(snapshot: dict) -> str:
    active = [p for p in snapshot["projects"] if p["status"] in {"active", "blocked"}]
    overdue = sum(len(p["overdue_tasks"]) for p in snapshot["projects"])
    zone = ZoneInfo(snapshot.get("timezone") or "Australia/Melbourne")
    def event_day(event):
        start = datetime.fromisoformat(event["start_at"])
        if start.tzinfo is None:
            start = start.replace(tzinfo=timezone.utc)
        return start.astimezone(zone).date().isoformat()
    today_events = len([event for event in snapshot["events"] if event_day(event) == snapshot["date"]])
    new = snapshot.get("new_opportunities", len([item for item in snapshot["opportunities"] if item["stage"] == "new"]))
    bits = [f"{len(active)} active project{'s' if len(active) != 1 else ''}",
            f"{today_events} calendar event{'s' if today_events != 1 else ''} today"]
    if overdue:
        bits.append(f"{overdue} overdue task{'s' if overdue != 1 else ''}")
    if new:
        bits.append(f"{new} new opportunit{'ies' if new != 1 else 'y'} to review")
    expired = snapshot.get("expired_opportunities", 0)
    if expired:
        bits.append(f"{expired} expired opportunit{'ies' if expired != 1 else 'y'} to close or update")
    return " · ".join(bits)


def briefing_json(row: DailyBriefing) -> dict:
    try:
        content = json.loads(row.content)
    except (TypeError, json.JSONDecodeError):
        content = {}
    return {"id": row.id, "date_key": row.date_key, "timezone": row.timezone,
            "content": content, "created_at": row.created_at.isoformat(),
            "updated_at": row.updated_at.isoformat()}
