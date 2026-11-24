"""One message about the day becomes one plan: missions for the day, calendar blocks and quest notes, approved together."""
ODDS_AND_ENDS = "Odds and ends"
import asyncio
import json
import logging
import re
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlmodel import Session, select

from . import calendar_service, tools
from .models import CalendarEvent, Commitment, Project, ProjectTask, ProposedBlock

log = logging.getLogger(__name__)


def looks_like_day_plan(content: str) -> bool:
    """Spot a stated plan for a day, as opposed to a question about one or a single request."""
    text = content.casefold().strip()
    if len(text) < 70 or "?" in text:
        return False
    names_day = re.search(r"\b(?:today|tomorrow|tonight|this (?:morning|afternoon|evening)|(?:mon|tues|wednes|thurs|fri|satur|sun)day)\b", text)
    announces = re.search(r"\bpriorit(?:y|ies)\b|\b(?:my|the) (?:plan|agenda|day)\b|\bi(?:'|’)?m (?:going to|gonna|working|doing)\b|\bi am (?:going to|working|doing)\b|\bi(?:'|’)?ll\b|\bi will\b|\bwe(?:'|’)?ll\b", text)
    steps = re.search(r"\bthen\b|\bafter (?:that|lunch)\b|\bfollowed by\b|\bfirst\b|\blater\b", text)
    return bool(names_day and announces and steps)


def _zone(session: Session) -> ZoneInfo:
    from .notifications import settings_for
    try:
        return ZoneInfo(settings_for(session).timezone)
    except Exception:
        return ZoneInfo("UTC")


def _project_id(session: Session, value) -> int | None:
    """Accept an id, or a title when the model sends one instead."""
    if value in (None, ""):
        return None
    try:
        return int(value) if session.get(Project, int(value)) else None
    except (TypeError, ValueError):
        matches = list(session.exec(select(Project).where(Project.title.ilike(str(value).strip()))).all())
        return matches[0].id if len(matches) == 1 else None


def _moment(value, zone: ZoneInfo) -> datetime:
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return (parsed if parsed.tzinfo else parsed.replace(tzinfo=zone)).astimezone(timezone.utc)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _clash(session: Session, start: datetime, end: datetime, planned: list[tuple[datetime, datetime, str]]) -> str | None:
    event = session.exec(select(CalendarEvent).where(CalendarEvent.start_at < end, CalendarEvent.end_at > start,
                                                     calendar_service.busy_event_clause())).first()
    if event:
        return event.title
    block = session.exec(select(ProposedBlock).where(ProposedBlock.status.in_(["proposed", "approved"]),
                                                     ProposedBlock.start_at < end, ProposedBlock.end_at > start)).first()
    if block:
        return block.title
    return next((title for other_start, other_end, title in planned if other_start < end and other_end > start), None)


def _time_label(start: datetime, end: datetime, zone: ZoneInfo) -> str:
    def clock(value: datetime) -> str:
        return value.astimezone(zone).strftime("%-I:%M %p").replace(":00", "").lower()
    return f"{clock(start)}–{clock(end)}"


def build(session: Session, args: dict) -> dict:
    """Validate a plan_day call into a checklist. Items that clash start unticked rather than being dropped."""
    from .crew_life import local_today
    zone = _zone(session)
    today = local_today(session)
    try:
        day = date.fromisoformat(str(args.get("date") or today.isoformat())[:10])
    except ValueError:
        day = today
    items: list[dict] = []
    warnings = [str(item)[:200] for item in (args.get("warnings") or []) if str(item).strip()][:5]

    for raw in (args.get("missions") or []) + (args.get("commitments") or []):
        title = str(raw.get("title", "")).strip()[:240]
        if title:
            items.append({"id": f"c{len(items)}", "kind": "commitment", "title": title, "checked": True,
                          "project_id": _project_id(session, raw.get("project_id"))})

    planned: list[tuple[datetime, datetime, str]] = []
    for raw in args.get("blocks") or []:
        title = str(raw.get("title", "")).strip()[:240]
        if not title:
            continue
        try:
            start, end = _moment(raw["start_at"], zone), _moment(raw["end_at"], zone)
        except (KeyError, TypeError, ValueError):
            warnings.append(f"I couldn't work out a time for {title}.")
            continue
        if end <= start:
            warnings.append(f"The times for {title} don't add up, so I left it out.")
            continue
        clash = _clash(session, start, end, planned)
        item = {"id": f"b{len(items)}", "kind": "block", "title": title, "checked": not clash,
                "start_at": start.isoformat(), "end_at": end.isoformat(), "when": _time_label(start, end, zone),
                "project_id": _project_id(session, raw.get("project_id")), "reason": str(raw.get("reason", ""))[:300]}
        if clash:
            item["warning"] = f"Overlaps with {clash}"
        else:
            planned.append((start, end, title))
        items.append(item)

    for raw in args.get("project_notes") or []:
        # The saved note gets its own date, so drop one the model already wrote.
        note = re.sub(r"^\d{4}-\d{2}-\d{2}[:\s-]*", "", str(raw.get("note", "")).strip())[:500]
        if not note:
            continue
        project_id = _project_id(session, raw.get("project_id"))
        project = session.get(Project, project_id) if project_id else None
        if project is None:
            warnings.append(f"I couldn't match a project for this note: {note[:80]}")
            continue
        items.append({"id": f"n{len(items)}", "kind": "note", "title": note, "checked": True, "project_id": project.id, "project": project.title})

    if not items:
        return {"error": "I couldn't pull anything concrete from that to plan. What's the first thing on your list?"}

    day_start = datetime.combine(day, time.min, zone).astimezone(timezone.utc)
    booked = session.exec(select(CalendarEvent).where(CalendarEvent.start_at < day_start + timedelta(days=1), CalendarEvent.end_at > day_start)
                          .order_by(CalendarEvent.start_at)).all()
    fixed = [{"title": event.title, "when": "All day" if event.all_day else _time_label(_aware(event.start_at), _aware(event.end_at), zone)}
             for event in booked][:8]
    label = "today" if day == today else f"{day:%a %d %b}"
    return {"summary": str(args.get("reply") or "").strip()[:800] or f"Here's the plan for {label}.",
            "action": {"tool": "plan_day", "arguments": {"date": day.isoformat(), "label": label, "items": items, "fixed": fixed,
                                                         "warnings": warnings, "crew_member_id": args.get("crew_member_id"),
                                                         "created_by": str(args.get("created_by", ""))[:80]}}}


async def _add_block(session: Session, item: dict, created_by: str) -> None:
    start, end = _moment(item["start_at"], ZoneInfo("UTC")), _moment(item["end_at"], ZoneInfo("UTC"))
    clash = _clash(session, start, end, [])
    if clash:
        raise ValueError(f"It now overlaps with {clash}.")
    uid = await asyncio.to_thread(calendar_service.create_event, item["title"], start, end, item.get("reason", ""))
    block = ProposedBlock(title=item["title"], start_at=start, end_at=end, project_id=item.get("project_id"), reason=item.get("reason", ""),
                          status="approved", created_by=created_by or "Crew", external_uid=uid)
    session.add(block)
    calendar_service.remember_created_event(session, block, uid)
    session.commit()


def _odds_and_ends(session: Session) -> Project:
    quest = session.exec(select(Project).where(Project.title == ODDS_AND_ENDS, Project.status != "archived")).first()
    if quest is None:
        quest = tools.create_project(session, Project(title=ODDS_AND_ENDS, status="active", quest_type="side", category="General",
                                                      description="Day-to-day things that don't belong to a bigger quest."))
    elif quest.status == "done":
        quest = tools.update_project(session, quest.id, {"status": "active"})
    return quest


async def resolve(session: Session, message, approved: bool, selected: list[str] | None = None):
    """Apply the ticked items. Each one stands alone, so a calendar failure can't lose the rest, and the card says what happened."""
    if message.approval_status != "pending":
        raise ValueError("This plan has already been resolved.")
    action = json.loads(message.approval_action)
    args = action["arguments"]
    if not approved:
        message.approval_status = "rejected"
        session.add(message)
        session.commit()
        session.refresh(message)
        return message
    chosen = set(selected) if selected is not None else {item["id"] for item in args["items"] if item.get("checked")}
    day = date.fromisoformat(args["date"])
    for item in args["items"]:
        if item["id"] not in chosen:
            item["result"] = "skipped"
            continue
        try:
            if item["kind"] == "commitment":
                # A to-do for the day is a mission due that day, in its quest or the catch-all side quest.
                quest = session.get(Project, item["project_id"]) if item.get("project_id") else None
                quest = quest or _odds_and_ends(session)
                exists = session.exec(select(ProjectTask).where(ProjectTask.project_id == quest.id, ProjectTask.title == item["title"],
                                                                ProjectTask.status != "done")).first()
                if exists:
                    tools.update_project_task(session, exists.id, {"due_date": day})
                else:
                    tools.create_project_task(session, quest.id, ProjectTask(title=item["title"], due_date=day), source="crew")
            elif item["kind"] == "note":
                project = session.get(Project, item["project_id"])
                if project is None:
                    raise ValueError("That project no longer exists.")
                entry = f"{day:%d %b}: {item['title']}"
                tools.update_project(session, project.id, {"notes": f"{entry}\n\n{project.notes}".strip()})
            else:
                await _add_block(session, item, args.get("created_by", ""))
            item["result"] = "done"
        except Exception as exc:
            session.rollback()
            log.warning("Plan item %s was not applied (%s)", item["kind"], type(exc).__name__)
            item["result"] = "failed"
            item["error"] = str(exc)[:200] if isinstance(exc, (ValueError, RuntimeError)) else "Could not reach the calendar."
    message.approval_action = json.dumps(action, ensure_ascii=False)
    message.approval_status = "approved"
    session.add(message)
    session.commit()
    session.refresh(message)
    return message


async def resolve_typed_reply(session: Session, message, approved: bool, resolve_approval) -> str | None:
    """A typed yes or no does what the card's buttons do, including writes that need iCloud. Returns an error to show, if any."""
    from fastapi import HTTPException
    from .api.common import _resolve_chat_calendar_action
    try:
        if await _resolve_chat_calendar_action(session, message, approved) is None:
            resolve_approval(session, message, approved)
    except HTTPException as exc:
        session.rollback()
        return str(exc.detail)
    except ValueError as exc:
        session.rollback()
        return str(exc)
    return None
