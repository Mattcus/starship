"""The Quarters (Phase 5): home, family and life admin, in separate sections so none of it is overwhelming.

Slice A is life admin (renewals, appointments, enrolments, documents) and the pressing list: everything due soon
or overdue, in one list. Plain rules only. The top pressing item can take a Bridge slot, where the Bridge's own
scoring decides; Steward Hugo mentions a thing once on the day it starts pressing, inside the daily budget.
"""
from __future__ import annotations

import calendar
import json
from datetime import date, datetime, timedelta, timezone

from sqlmodel import Session, select

from . import day_context
from .models import AdminItem, Room

ROOM = "quarters"
KINDS = {"renewal": "Renewals", "appointment": "Appointments", "enrolment": "Enrolments", "document": "Documents"}
WARN_DAYS = {"renewal": 30, "appointment": 2, "enrolment": 21, "document": 0}  # how far ahead each kind starts pressing
MAX_WARN = 180
MAX_REPEAT = 120


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _today(session: Session, now: datetime | None = None) -> date:
    return (now or _now()).astimezone(day_context.zone_for(session)).date()


def seed(session: Session) -> bool:
    """Open the Quarters the first time, like the Kitchen and the Gym (D17). A room Marcus switched off stays off."""
    room = session.get(Room, ROOM)
    if room is None or room.setup_status != "not_started" or json.loads(room.modules or "[]") != ["setup"]:
        return False
    room.modules, room.setup_status, room.updated_at = json.dumps(["quarters"]), "done", _now()
    if room.state == "dimmed":
        room.state = "on"
    session.add(room)
    session.commit()
    return True


# ---------------------------------------------------------------- life admin

def add_months(day: date, months: int) -> date:
    month = day.month - 1 + months
    year, month = day.year + month // 12, month % 12 + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def _words(value, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit]


def _int(value, low: int, high: int, default: int | None) -> int | None:
    try:
        return max(low, min(high, int(value)))
    except (TypeError, ValueError):
        return default


def _date(value) -> date | None:
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10]) if value else None
    except ValueError:
        return None


def _time(value) -> str:
    text = str(value or "").strip()
    try:
        return datetime.strptime(text, "%H:%M").strftime("%H:%M") if text else ""
    except ValueError:
        return ""


def items(session: Session) -> list[AdminItem]:
    return list(session.exec(select(AdminItem).where(AdminItem.archived.is_(False)).order_by(AdminItem.id)).all())


def save_item(session: Session, data: dict, now: datetime | None = None) -> AdminItem:
    """Add or change one item. Safe to repeat: the same client_id (or id) updates the same row."""
    now = now or _now()
    row = None
    if data.get("id"):
        row = session.get(AdminItem, int(data["id"]))
    if row is None and data.get("client_id"):
        row = session.exec(select(AdminItem).where(AdminItem.client_id == data["client_id"])).first()
    if row is None:
        row = AdminItem(client_id=_words(data.get("client_id"), 120), room=ROOM, created_at=now)
    kind = data.get("kind") if data.get("kind") in KINDS else (row.kind if row.id else "renewal")
    title = _words(data.get("title"), 160)
    if not title and not row.title:
        raise ValueError("Give it a name")
    row.kind, row.title = kind, title or row.title
    for field, limit in (("person", 60), ("place", 160), ("kept_at", 160), ("notes", 1000)):
        if field in data:
            setattr(row, field, _words(data[field], limit) if field != "notes" else str(data[field] or "")[:limit].strip())
    if "due" in data:
        row.due = None if kind == "document" and not data.get("due") else _date(data.get("due"))
    if "due_time" in data:
        row.due_time = _time(data.get("due_time"))
    if "warn_days" in data or not row.id:
        row.warn_days = _int(data.get("warn_days"), 0, MAX_WARN, WARN_DAYS[kind])
    if "repeat_months" in data:
        row.repeat_months = _int(data.get("repeat_months"), 0, MAX_REPEAT, 0)
    if "cost_cents" in data:
        row.cost_cents = _int(data.get("cost_cents"), 0, 100_000_000, None)
    if data.get("status") in ("open", "done"):
        row.status = data["status"]
    row.updated_at = now
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def mark_done(session: Session, row: AdminItem, now: datetime | None = None) -> AdminItem:
    """Done: a repeating renewal rolls its date on (past today); anything else is finished."""
    today = _today(session, now)
    row.done_on = today
    if row.repeat_months and row.due:
        due = add_months(row.due, row.repeat_months)  # done early still counts for this round
        while due <= today:
            due = add_months(due, row.repeat_months)
        row.due, row.status = due, "open"
    else:
        row.status = "done"
    row.updated_at = now or _now()
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def remove_item(session: Session, row: AdminItem) -> None:
    row.archived, row.updated_at = True, _now()
    session.add(row)
    session.commit()


def when_words(due: date, today: date, due_time: str = "") -> str:
    gap = (due - today).days
    at = f" at {datetime.strptime(due_time, '%H:%M').strftime('%-I:%M %p').lower()}" if due_time else ""
    if gap < 0:
        return f"{-gap} day{'s' if gap != -1 else ''} overdue"
    if gap == 0:
        return f"Today{at}"
    if gap == 1:
        return f"Tomorrow{at}"
    if gap < 7:
        return f"{due:%A}{at}"
    return f"In {gap} days ({due:%-d %b})"


def pressing(session: Session, today: date) -> list[dict]:
    """Everything due soon or overdue in the Quarters, most urgent first. Later slices add home jobs, birthdays and more."""
    found = []
    for row in items(session):
        if row.status != "open" or row.due is None or row.kind == "document":
            continue
        starts = row.due - timedelta(days=row.warn_days)
        if starts <= today:
            found.append({"key": f"admin-{row.id}", "section": "admin", "kind": row.kind, "id": row.id, "title": row.title,
                          "person": row.person, "due": row.due.isoformat(), "when": when_words(row.due, today, row.due_time),
                          "overdue": row.due < today, "starts": starts.isoformat()})
    found.sort(key=lambda item: (item["due"], item["title"]))
    return found


def item_json(row: AdminItem, today: date) -> dict:
    return {"id": row.id, "client_id": row.client_id, "kind": row.kind, "title": row.title, "person": row.person,
            "due": row.due.isoformat() if row.due else None, "due_time": row.due_time, "warn_days": row.warn_days,
            "repeat_months": row.repeat_months, "place": row.place, "kept_at": row.kept_at, "cost_cents": row.cost_cents,
            "notes": row.notes, "status": row.status, "done_on": row.done_on.isoformat() if row.done_on else None,
            "when": when_words(row.due, today, row.due_time) if row.due and row.status == "open" else "",
            "pressing": bool(row.due and row.status == "open" and row.kind != "document" and row.due - timedelta(days=row.warn_days) <= today)}


def _sort_key(row: AdminItem):
    return (row.status != "open", row.due or date.max, row.title.lower())


# ---------------------------------------------------------------- the screen, the carousel and the Bridge

def screen(session: Session, now: datetime | None = None) -> dict:
    now = now or _now()
    today = _today(session, now)
    rows = sorted(items(session), key=_sort_key)
    return {
        "date": today.isoformat(),
        "pressing": pressing(session, today),
        "admin": [item_json(row, today) for row in rows],
        "kinds": [{"key": key, "label": label, "warn_days": WARN_DAYS[key]} for key, label in KINDS.items()],
        "generated_at": now.isoformat(),
    }


def glance(session: Session) -> dict:
    today = _today(session)
    rows = pressing(session, today)
    if not rows:
        count = sum(row.status == "open" for row in items(session))
        return {"line": "Nothing pressing", "detail": f"{count} thing{'s' if count != 1 else ''} on the list" if count else "Add renewals and appointments",
                "badge": 0, "highlights": []}
    overdue = sum(row["overdue"] for row in rows)
    highlights = [{"label": row["when"], "value": row["title"], "symbol": "exclamationmark.circle.fill" if row["overdue"] else "calendar",
                   "progress": None, "cents": None} for row in rows[:3]]
    return {"line": f"{len(rows)} thing{'s' if len(rows) != 1 else ''} pressing", "detail": f"{overdue} overdue" if overdue else f"Next: {rows[0]['title']}",
            "badge": overdue, "highlights": highlights}


def bridge_candidates(session: Session, today: date) -> list[dict]:
    """Only the top pressing item may take a Bridge slot; the Bridge's scoring decides if it shows."""
    rows = pressing(session, today)
    if not rows:
        return []
    top = rows[0]
    gap = (date.fromisoformat(top["due"]) - today).days
    base = 58.0 + min(15.0, -gap * 2.0) if gap < 0 else 50.0 if gap <= 1 else 40.0 if gap <= 7 else 30.0
    return [{"key": f"admin-{top['id']}-{top['due']}", "kind": "admin", "track": "life", "base": base, "title": top["title"],
             "detail": " · ".join(bit for bit in (top["when"], top["person"], KINDS[top["kind"]][:-1]) if bit),
             "room": ROOM, "admin_id": top["id"], "bonus": 0.0}]


def starting_today(session: Session, today: date) -> list[dict]:
    """Items that start pressing today, or are due today: the Steward mentions these once."""
    return [row for row in pressing(session, today) if row["starts"] == today.isoformat() or row["due"] == today.isoformat()]


def chat_context(session: Session) -> str:
    today = _today(session)
    rows = sorted([row for row in items(session) if row.status == "open"], key=_sort_key)
    if not rows:
        return "Life admin: nothing on the list yet. Marcus adds renewals, appointments, enrolments and documents in the Quarters."
    listed = "; ".join(f"{row.title} ({row.kind}{', ' + row.person if row.person else ''}"
                       f"{', ' + when_words(row.due, today, row.due_time) if row.due else ''}"
                       f"{', kept at ' + row.kept_at if row.kept_at else ''})" for row in rows[:20])
    return f"Life admin in the Quarters: {listed}. Pressing now: {', '.join(row['title'] for row in pressing(session, today)) or 'nothing'}."
