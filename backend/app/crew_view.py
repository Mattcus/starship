"""Crew chat shaped for the iPhone app: plain-English proposals, and the latest crew note for each room. No AI here."""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone

from sqlmodel import Session, select

from . import daily_briefings
from .models import (ChatMessage, ChatThread, Commitment, CrewMember, DailyBriefing, Nudge, Opportunity, Project, ProjectTask,
                     TeamChatMessage)

CREW_NOTE_KINDS = ("crew_review", "follow_up", "meeting")
NOTE_HOURS = 24
FIELD_NAMES = {"deadline": "date", "due_date": "due date", "status": "status", "priority": "priority", "title": "title",
               "estimate_minutes": "estimate", "progress": "progress", "description": "details", "notes": "notes"}
# Bookkeeping the server sets alongside a real change; not worth a line on the card.
HIDDEN_FIELDS = {"deadline_status"}


def _when(value) -> str:
    try:
        return date.fromisoformat(str(value)[:10]).strftime("%a %-d %b")
    except ValueError:
        return str(value)


def _value(field: str, value) -> str:
    if value in (None, ""):
        return "nothing"
    if field in {"deadline", "due_date"}:
        return _when(value)
    if field == "estimate_minutes":
        return f"{int(value) // 60}h {int(value) % 60:02d}m" if int(value) >= 60 else f"{value} min"
    return str(value).replace("_", " ")[:80]


def _change_lines(changes: dict) -> list[str]:
    return [f"{FIELD_NAMES.get(key, key.replace('_', ' ')).capitalize()} → {_value(key, value)}"
            for key, value in changes.items() if key not in HIDDEN_FIELDS][:5]


def proposal(session: Session, action_text: str) -> dict | None:
    """What a crew member wants to do, in a sentence Marcus can approve or decline."""
    try:
        action = json.loads(action_text or "{}")
    except json.JSONDecodeError:
        return None
    if not action:
        return None
    tool, args = action.get("tool", ""), action.get("arguments", {}) or {}
    project = session.get(Project, args["project_id"]) if isinstance(args.get("project_id"), int) else None
    task = session.get(ProjectTask, args["task_id"]) if isinstance(args.get("task_id"), int) else None
    name = project.title if project else "a project"
    if tool == "create_project":
        title, lines = f"Start a new project: {args.get('title', 'Untitled')}", [args.get("description", "")[:200]]
    elif tool == "update_project":
        changes = args.get("changes", {}) or {}
        title = f"Change {name}"
        lines = _change_lines(changes)
    elif tool == "create_project_task":
        title = f"Add a mission to {name}: {args.get('title', '')}"
        lines = [f"Due {_when(args['due_date'])}" if args.get("due_date") else "", args.get("description", "")[:160]]
    elif tool == "update_project_task":
        changes = args.get("changes", {}) or {key: value for key, value in args.items() if key != "task_id"}
        title = f"Change {task.title if task else 'a mission'}"
        lines = _change_lines(changes)
    elif tool == "update_commitment":
        commitment = session.get(Commitment, args.get("commitment_id")) if isinstance(args.get("commitment_id"), int) else None
        title = f"Mark “{commitment.title if commitment else 'a commitment'}” {args.get('status', 'updated')}"
        lines = [args.get("note", "")]
    elif tool == "move_opportunity":
        item = session.get(Opportunity, args["opportunity_id"]) if isinstance(args.get("opportunity_id"), int) else None
        verb = "Shortlist" if args.get("to") == "shortlisted" else "Park"
        title = f"{verb} {item.title if item else 'an opportunity'}"
        lines = [args.get("reason", "")[:200], f"Look again {_when(args['revisit_on'])}" if args.get("revisit_on") else ""]
    elif tool == "suggest_content_idea":
        side = "Flammington Studios" if args.get("side") == "business" else "Personal"
        title, lines = f"Add an idea to Comms: {args.get('title', '')}", [args.get("notes", "")[:200], side]
    elif tool == "suggest_style_rule":
        from . import outfits
        label = outfits.RULES.get(args.get("key", ""), (None, "a style rule"))[1]
        value = args.get("value")
        shown = outfits.COLOUR_MOODS.get(value, value) if args.get("key") == "colour_mood" else ("on" if value is True else "off" if value is False else value)
        title, lines = f"Wardrobe: set {label} to {shown}", [args.get("why", "")[:200]]
    elif tool == "bring_in_crew":
        title, lines = "Bring other crew into this", [args.get("summary", "")[:200]]
    elif "calendar" in tool or "block" in tool:
        title = "Change your calendar"
        lines = [f"{args.get('title', '')} {_when(args['start_at']) if args.get('start_at') else ''}".strip()]
    else:
        title, lines = tool.replace("_", " ").capitalize(), []
    return {"tool": tool, "title": title, "lines": [line for line in lines if line]}


def _iso(value: datetime) -> str:
    return (value if value.tzinfo else value.replace(tzinfo=timezone.utc)).isoformat()


def message_json(session: Session, row, speaker: str) -> dict:
    pending = bool(row.approval_action) and row.approval_status == "pending"
    return {"id": row.id, "role": row.role, "speaker": "You" if row.role == "user" else speaker, "content": row.content,
            "kind": row.kind, "created_at": _iso(row.created_at),
            "approval": ({**(proposal(session, row.approval_action) or {}), "status": row.approval_status or "pending", "pending": pending}
                         if row.approval_action else None)}


def page_json(session: Session, page: dict, speaker: str | None = None) -> dict:
    return {"messages": [message_json(session, row, speaker or getattr(row, "speaker", "The Crew")) for row in page["messages"]],
            "has_more": page["has_more"], "name": speaker or "Everyone"}


def sent_with(session: Session, key: str, client_id: str):
    """The message Marcus already sent with this phone id, if any."""
    if not client_id:
        return None
    if key == "main":
        return session.exec(select(TeamChatMessage).where(TeamChatMessage.client_id == client_id)).first()
    return session.exec(select(ChatMessage).where(ChatMessage.client_id == client_id)).first()


def tag_sent(session: Session, key: str, content: str, client_id: str, thread_id: int | None = None) -> None:
    if not client_id:
        return
    if key == "main":
        query = select(TeamChatMessage).where(TeamChatMessage.role == "user", TeamChatMessage.content == content,
                                              TeamChatMessage.client_id == "").order_by(TeamChatMessage.id.desc())
    else:
        query = select(ChatMessage).where(ChatMessage.thread_id == thread_id, ChatMessage.role == "user", ChatMessage.content == content,
                                          ChatMessage.client_id == "").order_by(ChatMessage.id.desc())
    row = session.exec(query).first()
    if row:
        row.client_id = client_id
        session.add(row)
        session.commit()


# ---------------------------------------------------------------- crew notes in rooms

def room_notes(session: Session, today: date, now: datetime | None = None) -> dict[int, dict]:
    """The latest thing each crew member has to say, keyed by member id: today's briefing note, else a recent crew nudge."""
    now = now or datetime.now(timezone.utc)
    members = {member.name.casefold(): member for member in session.exec(select(CrewMember)).all()}
    notes: dict[int, dict] = {}
    since = now - timedelta(hours=NOTE_HOURS)
    for nudge in session.exec(select(Nudge).where(Nudge.kind.in_(CREW_NOTE_KINDS), Nudge.crew_member_id.is_not(None),
                                                  Nudge.created_at >= since).order_by(Nudge.created_at)).all():
        notes[nudge.crew_member_id] = {"text": (nudge.title or nudge.message)[:140], "at": _iso(nudge.created_at)}
    briefing = session.exec(select(DailyBriefing).where(DailyBriefing.date_key == today.isoformat())).first()
    if briefing:
        for note in daily_briefings.briefing_json(briefing)["content"].get("crew_notes", []) or []:
            member = members.get(str(note.get("speaker", "")).casefold())
            if member and note.get("message"):
                notes.setdefault(member.id, {"text": note["message"][:140], "at": _iso(briefing.updated_at)})
    return notes
