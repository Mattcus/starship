"""Search for the iPhone app: the web app's search, plus calendar events and habits, each with where to open it."""
from __future__ import annotations

from datetime import timezone

from sqlmodel import Session, select

from . import day_context

from .api import today as web
from .models import CalendarEvent, Habit, Routine

# The web search's types, as the phone groups them.
GROUPS = {"project": "Projects", "task": "Missions", "event": "Calendar", "habit": "Habits", "goal": "Goals",
          "opportunity": "Opportunities", "contact": "Contacts", "memory": "Memories", "chat": "Chat"}
ORDER = list(GROUPS)


def _route(row: dict) -> str | None:
    kind = row["type"]
    if kind == "project":
        return f"project:{row['id']}"
    if kind == "task" and row.get("project_id"):
        return f"project:{row['project_id']}"
    if kind == "event":
        return f"event:{row['id']}"
    if kind == "chat":
        conversation = str(row.get("conversation", ""))
        return "chat:main" if conversation == "main" else f"chat:{conversation.removeprefix('member-')}"
    if kind == "habit":
        return "habits"
    if kind == "opportunity":
        return f"opportunity:{row['id']}"
    if kind == "contact":
        return f"contact:{row['id']}"
    return None


def run(session: Session, q: str) -> dict:
    term = q.strip()
    if len(term) < 2:
        return {"query": term, "groups": []}
    results = list(web.search(term, session)["results"])
    match = f"%{term}%"
    events = session.exec(select(CalendarEvent).where(CalendarEvent.title.ilike(match) | CalendarEvent.description.ilike(match))
                          .order_by(CalendarEvent.start_at.desc()).limit(10)).all()
    zone = day_context.zone_for(session)
    for event in events:
        start = (event.start_at if event.start_at.tzinfo else event.start_at.replace(tzinfo=timezone.utc)).astimezone(zone)
        results.append({"type": "event", "id": event.id, "title": event.title,
                        "detail": start.strftime("%a %-d %b %Y") + (f" · {event.calendar_name}" if event.calendar_name else "")})
    for item in session.exec(select(Habit).where(Habit.title.ilike(match), Habit.active.is_(True)).limit(5)).all():
        results.append({"type": "habit", "id": item.id, "title": item.title, "detail": f"Habit · {item.streak} in a row"})
    for item in session.exec(select(Routine).where(Routine.title.ilike(match), Routine.active.is_(True)).limit(5)).all():
        results.append({"type": "habit", "id": item.id, "title": item.title, "detail": "Routine"})
    groups = []
    for kind in ORDER:
        rows = [{"kind": row["type"], "id": row["id"], "title": row["title"], "detail": row.get("detail") or "", "route": _route(row)}
                for row in results if row["type"] == kind]
        if rows:
            groups.append({"key": kind, "title": GROUPS[kind], "results": rows})
    return {"query": term, "groups": groups}
