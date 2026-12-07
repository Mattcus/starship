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
from .models import AdminItem, Goal, HomeJob, HomeProject, Room, ShoppingItem, Warranty, WishItem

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
    found += home_pressing(session, today)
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
        "home": home_json(session, today),
        "generated_at": now.isoformat(),
    }


def glance(session: Session) -> dict:
    today = _today(session)
    rows = pressing(session, today)
    if not rows:
        count = sum(row.status == "open" for row in items(session)) + len(jobs(session))
        return {"line": "Nothing pressing", "detail": f"{count} thing{'s' if count != 1 else ''} on the list" if count else "Add home jobs and life admin",
                "badge": 0, "highlights": []}
    overdue = sum(row["overdue"] for row in rows)
    highlights = [{"label": row["when"], "value": row["title"], "symbol": "exclamationmark.circle.fill" if row["overdue"] else "calendar",
                   "progress": None, "cents": None} for row in rows[:3]]
    return {"line": f"{len(rows)} thing{'s' if len(rows) != 1 else ''} pressing", "detail": f"{overdue} overdue" if overdue else f"Next: {rows[0]['title']}",
            "badge": overdue, "highlights": highlights}


def bridge_candidates(session: Session, today: date, now: datetime | None = None) -> list[dict]:
    """Bin night the evening before, and the top pressing item; the Bridge's scoring decides if they show.
    Done on the Bridge ticks the item here (the key says which: admin-, homejob- or warranty-<id>)."""
    found = [{"key": f"homejob-{row.id}-{row.next_due.isoformat()}", "kind": "admin", "track": "life", "base": 75.0,
              "title": f"{row.title} tonight", "detail": f"Due tomorrow · {every_words(row.every_days)}", "room": ROOM, "bonus": 0.0}
             for row in bin_night(session, now)]
    rows = pressing(session, today)
    if rows:
        top = rows[0]
        gap = (date.fromisoformat(top["due"]) - today).days
        base = 58.0 + min(15.0, -gap * 2.0) if gap < 0 else 50.0 if gap <= 1 else 40.0 if gap <= 7 else 30.0
        label = {**{key: label[:-1] for key, label in KINDS.items()}, "job": "Home", "warranty": "Home"}.get(top["kind"], "")
        found.append({"key": f"{top['key']}-{top['due']}", "kind": "admin", "track": "life", "base": base, "title": top["title"],
                      "detail": " · ".join(bit for bit in (top["when"], top["person"], label) if bit),
                      "room": ROOM, "admin_id": top["id"] if top["section"] == "admin" else None, "bonus": 0.0})
    return found


def done_from_key(session: Session, key: str) -> bool:
    """Done on a Bridge suggestion from the Quarters: tick the life admin item or the home job it names."""
    bits = key.split("-")
    if len(bits) < 2 or not bits[1].isdigit():
        return False
    if bits[0] == "admin":
        row = session.get(AdminItem, int(bits[1]))
        if row and row.status == "open" and not row.archived:
            mark_done(session, row)
            return True
    if bits[0] == "homejob":
        row = session.get(HomeJob, int(bits[1]))
        if row and not row.archived:
            job_done(session, row)
            return True
    return False


def starting_today(session: Session, today: date) -> list[dict]:
    """Items that start pressing today, or are due today: the Steward mentions these once."""
    # Home jobs come round every week or so: they show in the room and on the Bridge, never as a message.
    return [row for row in pressing(session, today) if row["kind"] != "job"
            and (row["starts"] == today.isoformat() or row["due"] == today.isoformat())]


def chat_context(session: Session) -> str:
    today = _today(session)
    rows = sorted([row for row in items(session) if row.status == "open"], key=_sort_key)
    if not rows:
        listed = "nothing on the list yet (Marcus adds renewals, appointments, enrolments and documents himself)"
    else:
        listed = None
    listed = listed or "; ".join(f"{row.title} ({row.kind}{', ' + row.person if row.person else ''}"
                       f"{', ' + when_words(row.due, today, row.due_time) if row.due else ''}"
                       f"{', kept at ' + row.kept_at if row.kept_at else ''})" for row in rows[:20])
    home = "; ".join(f"{row.title} ({_soft(every_words(row.every_days))}, next {_soft(when_words(row.next_due, today))})"
                     for row in jobs(session) if row.next_due) or "none"
    projects_line = ", ".join(f"{row.title} (next: {project_json(row)['next_step'] or 'done'})" for row in projects(session)
                              if row.status == "open") or "none"
    return (f"Life admin in the Quarters: {listed}. Home jobs: {home}. Home projects: {projects_line}. "
            f"Pressing now: {', '.join(row['title'] for row in pressing(session, today)) or 'nothing'}.")


# ---------------------------------------------------------------- slice B: the home

EVERY = {7: "Every week", 14: "Every fortnight", 30: "Every month", 91: "Every 3 months", 182: "Every 6 months", 365: "Every year"}
WARRANTY_WARN_DAYS = 30
EVENING_FROM_HOUR = 16  # "bins out tonight" shows on the Bridge from 4 pm the day before


def _soft(words: str) -> str:
    """'In 12 days (19 Dec)' → 'in 12 days (19 Dec)', for the middle of a sentence."""
    return words[:1].lower() + words[1:]


def every_words(days: int) -> str:
    return EVERY.get(days) or (f"Every {days // 7} weeks" if days % 7 == 0 else f"Every {days} days")


def _by_key(session: Session, model, data: dict):
    row = session.get(model, int(data["id"])) if data.get("id") else None
    if row is None and data.get("client_id"):
        row = session.exec(select(model).where(model.client_id == data["client_id"])).first()
    return row


def _cents(value) -> int | None:
    return _int(value, 0, 100_000_000, None) if value not in (None, "") else None


def _steps(value) -> str:
    steps = []
    for item in value if isinstance(value, list) else []:
        text = _words((item or {}).get("text"), 160)
        if text:
            steps.append({"text": text, "done": bool(item.get("done"))})
    return json.dumps(steps[:30])


def jobs(session: Session) -> list[HomeJob]:
    return list(session.exec(select(HomeJob).where(HomeJob.archived.is_(False)).order_by(HomeJob.next_due, HomeJob.id)).all())


def save_job(session: Session, data: dict, now: datetime | None = None) -> HomeJob:
    now = now or _now()
    row = _by_key(session, HomeJob, data) or HomeJob(client_id=_words(data.get("client_id"), 120), room=ROOM, created_at=now)
    title = _words(data.get("title"), 160)
    if not title and not row.title:
        raise ValueError("Give it a name")
    row.title = title or row.title
    if "every_days" in data or not row.id:
        row.every_days = _int(data.get("every_days"), 1, 3650, 7)
    if "next_due" in data:
        row.next_due = _date(data.get("next_due")) or row.next_due or _today(session, now)
    elif row.next_due is None:
        row.next_due = _today(session, now)
    for field in ("warn_days",):
        if field in data:
            row.warn_days = _int(data[field], 0, 60, 0)
    if "evening_before" in data:
        row.evening_before = bool(data["evening_before"])
    if "notes" in data:
        row.notes = str(data["notes"] or "")[:1000].strip()
    row.updated_at = now
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def job_done(session: Session, row: HomeJob, now: datetime | None = None) -> HomeJob:
    """Done rolls the date on by its rhythm (bins stay on bin night), past today."""
    today = _today(session, now)
    due = (row.next_due or today) + timedelta(days=row.every_days)
    while due <= today:
        due += timedelta(days=row.every_days)
    row.next_due, row.last_done, row.updated_at = due, today, now or _now()
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def job_json(row: HomeJob, today: date) -> dict:
    return {"id": row.id, "client_id": row.client_id, "title": row.title, "every_days": row.every_days, "every": every_words(row.every_days),
            "next_due": row.next_due.isoformat() if row.next_due else None, "last_done": row.last_done.isoformat() if row.last_done else None,
            "warn_days": row.warn_days, "evening_before": row.evening_before, "notes": row.notes,
            "when": when_words(row.next_due, today) if row.next_due else "",
            "pressing": bool(row.next_due and row.next_due - timedelta(days=row.warn_days) <= today)}


def projects(session: Session) -> list[HomeProject]:
    return list(session.exec(select(HomeProject).where(HomeProject.archived.is_(False))
                             .order_by(HomeProject.status.desc(), HomeProject.id)).all())


def save_project(session: Session, data: dict, now: datetime | None = None) -> HomeProject:
    now = now or _now()
    row = _by_key(session, HomeProject, data) or HomeProject(client_id=_words(data.get("client_id"), 120), room=ROOM, created_at=now)
    title = _words(data.get("title"), 160)
    if not title and not row.title:
        raise ValueError("Give it a name")
    row.title = title or row.title
    if "steps" in data:
        row.steps = _steps(data["steps"])
    if "budget_cents" in data:
        row.budget_cents = _cents(data["budget_cents"])
    if "notes" in data:
        row.notes = str(data["notes"] or "")[:1000].strip()
    if data.get("status") in ("open", "done"):
        row.status = data["status"]
    row.updated_at = now
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def project_json(row: HomeProject) -> dict:
    steps = json.loads(row.steps or "[]")
    done = sum(step["done"] for step in steps)
    return {"id": row.id, "client_id": row.client_id, "title": row.title, "steps": steps, "budget_cents": row.budget_cents,
            "notes": row.notes, "status": row.status, "done_steps": done,
            "next_step": next((step["text"] for step in steps if not step["done"]), "")}


def wishes(session: Session, for_person: str | None = None) -> list[WishItem]:
    query = select(WishItem).where(WishItem.status != "removed")
    if for_person:
        query = query.where(WishItem.for_person == for_person)
    return list(session.exec(query.order_by(WishItem.status.desc(), WishItem.id)).all())


def save_wish(session: Session, data: dict, now: datetime | None = None) -> WishItem:
    now = now or _now()
    row = _by_key(session, WishItem, data) or WishItem(client_id=_words(data.get("client_id"), 120), room=ROOM, created_at=now)
    title = _words(data.get("title"), 160)
    if not title and not row.title:
        raise ValueError("Give it a name")
    row.title = title or row.title
    if "for_person" in data:
        row.for_person = _words(data["for_person"], 60).lower() or "home"
    if "price_cents" in data:
        row.price_cents = _cents(data["price_cents"])
    if "link" in data:
        row.link = str(data["link"] or "").strip()[:500]
    if "notes" in data:
        row.notes = str(data["notes"] or "")[:1000].strip()
    if data.get("status") in ("wanted", "got", "removed"):
        row.status = data["status"]
    row.updated_at = now
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def save_for(session: Session, row: WishItem) -> Goal:
    """Marcus's own tap: a savings goal on the Bridge for something on the wishlist. Made once; he fills it in."""
    goal = session.get(Goal, row.goal_id) if row.goal_id else None
    if goal is not None:
        return goal
    if not row.price_cents:
        raise ValueError("Add a price first")
    goal = Goal(title=f"Save for {row.title}"[:200], area="money", metric_label="$ saved", target_value=row.price_cents / 100,
                current_value=0.0, why="From the Quarters wishlist.", room="vault", track="life", source="phone")
    session.add(goal)
    session.commit()
    session.refresh(goal)
    row.goal_id, row.updated_at = goal.id, _now()
    session.add(row)
    session.commit()
    return goal


def wish_json(session: Session, row: WishItem) -> dict:
    goal = session.get(Goal, row.goal_id) if row.goal_id else None
    return {"id": row.id, "client_id": row.client_id, "title": row.title, "for_person": row.for_person, "price_cents": row.price_cents,
            "link": row.link, "notes": row.notes, "status": row.status, "goal_id": row.goal_id,
            "saved_cents": round((goal.current_value or 0) * 100) if goal else None}


def warranties(session: Session) -> list[Warranty]:
    return list(session.exec(select(Warranty).where(Warranty.archived.is_(False)).order_by(Warranty.ends_on, Warranty.id)).all())


def save_warranty(session: Session, data: dict, now: datetime | None = None) -> Warranty:
    now = now or _now()
    row = _by_key(session, Warranty, data) or Warranty(client_id=_words(data.get("client_id"), 120), room=ROOM, created_at=now)
    item = _words(data.get("item"), 160)
    if not item and not row.item:
        raise ValueError("Name the item")
    row.item = item or row.item
    if "bought_at" in data:
        row.bought_at = _words(data["bought_at"], 160)
    for field in ("bought_on", "ends_on"):
        if field in data:
            setattr(row, field, _date(data[field]))
    if "link" in data:
        row.link = str(data["link"] or "").strip()[:500]
    if "notes" in data:
        row.notes = str(data["notes"] or "")[:1000].strip()
    row.updated_at = now
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def warranty_json(row: Warranty, today: date) -> dict:
    left = (row.ends_on - today).days if row.ends_on else None
    return {"id": row.id, "client_id": row.client_id, "item": row.item, "bought_at": row.bought_at,
            "bought_on": row.bought_on.isoformat() if row.bought_on else None, "ends_on": row.ends_on.isoformat() if row.ends_on else None,
            "link": row.link, "notes": row.notes, "expired": left is not None and left < 0,
            "when": "" if left is None else ("Cover ended" if left < 0 else f"Cover ends {_soft(when_words(row.ends_on, today))}")}


def shopping(session: Session) -> list[ShoppingItem]:
    return list(session.exec(select(ShoppingItem).where(ShoppingItem.archived.is_(False))
                             .order_by(ShoppingItem.ticked, ShoppingItem.id)).all())


def add_shopping(session: Session, name: str, amount: str = "", client_id: str = "") -> ShoppingItem:
    client_id = _words(client_id, 120)
    if client_id:
        seen = session.exec(select(ShoppingItem).where(ShoppingItem.client_id == client_id)).first()
        if seen:
            return seen
    name = _words(name, 200)
    if not name:
        raise ValueError("Name the thing to buy")
    row = ShoppingItem(name=name, amount=_words(amount, 60), client_id=client_id, room=ROOM)
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def change_shopping(session: Session, row: ShoppingItem, changes: dict) -> ShoppingItem:
    if changes.get("ticked") is not None:
        row.ticked = bool(changes["ticked"])
    if changes.get("archived") is not None:
        row.archived = bool(changes["archived"])
    row.updated_at = _now()
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def clear_ticked_shopping(session: Session) -> int:
    rows = session.exec(select(ShoppingItem).where(ShoppingItem.ticked.is_(True), ShoppingItem.archived.is_(False))).all()
    for row in rows:
        row.archived, row.updated_at = True, _now()
        session.add(row)
    session.commit()
    return len(rows)


def home_json(session: Session, today: date) -> dict:
    from . import kitchen
    return {
        "jobs": [job_json(row, today) for row in jobs(session)],
        "projects": [project_json(row) for row in projects(session)],
        "wishes": [wish_json(session, row) for row in wishes(session, "home")],
        "warranties": [warranty_json(row, today) for row in warranties(session)],
        "shopping": [{"id": row.id, "client_id": row.client_id, "name": row.name, "amount": row.amount, "ticked": row.ticked}
                     for row in shopping(session)],
        "groceries": kitchen.groceries_json(session),
        "every": [{"days": days, "label": label} for days, label in EVERY.items()],
    }


def home_pressing(session: Session, today: date) -> list[dict]:
    found = []
    for row in jobs(session):
        if row.next_due and row.next_due - timedelta(days=row.warn_days) <= today:
            found.append({"key": f"homejob-{row.id}", "section": "home", "kind": "job", "id": row.id, "title": row.title, "person": "",
                          "due": row.next_due.isoformat(), "when": when_words(row.next_due, today), "overdue": row.next_due < today,
                          "starts": (row.next_due - timedelta(days=row.warn_days)).isoformat()})
    for row in warranties(session):
        if row.ends_on and today <= row.ends_on <= today + timedelta(days=WARRANTY_WARN_DAYS):
            found.append({"key": f"warranty-{row.id}", "section": "home", "kind": "warranty", "id": row.id,
                          "title": f"Warranty: {row.item}", "person": "", "due": row.ends_on.isoformat(),
                          "when": f"Ends {_soft(when_words(row.ends_on, today))}", "overdue": False,
                          "starts": (row.ends_on - timedelta(days=WARRANTY_WARN_DAYS)).isoformat()})
    return found


def bin_night(session: Session, now: datetime | None = None) -> list[HomeJob]:
    """Jobs to do this evening because they're due tomorrow (bins out), from 4 pm."""
    now = now or _now()
    local = now.astimezone(day_context.zone_for(session))
    if local.hour < EVENING_FROM_HOUR:
        return []
    tomorrow = local.date() + timedelta(days=1)
    return [row for row in jobs(session) if row.evening_before and row.next_due == tomorrow]
