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
from .models import AdminItem, Gathering, GiftIdea, Goal, HomeJob, HomeProject, KeyDate, Person, Room, ShoppingItem, Warranty, WishItem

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
    found += people_pressing(session, today)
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
        "people": people_json(session, today),
        "generated_at": now.isoformat(),
    }


def glance(session: Session) -> dict:
    today = _today(session)
    rows = pressing(session, today)
    if not rows:
        count = sum(row.status == "open" for row in items(session)) + len(jobs(session)) + len(people(session))
        return {"line": "Nothing pressing", "detail": f"{count} thing{'s' if count != 1 else ''} on the list" if count else "Add home jobs, people and life admin",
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
        label = "People" if top["section"] == "people" else label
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
    if bits[0] == "keydate":
        row = session.get(KeyDate, int(bits[1]))
        if row and not row.archived:
            key_date_done(session, row)
            return True
    if bits[0] == "person":
        row = session.get(Person, int(bits[1]))
        if row and not row.archived:
            in_touch(session, row)
            return True
    if bits[0] == "gathering":
        row = session.get(Gathering, int(bits[1]))
        if row and not row.archived:
            gathering_done(session, row)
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
    today_people = people(session, ("family", "friend"))
    people_line = "; ".join(f"{row.name} ({row.relationship or row.circle}, {_soft(ago_words(row.last_in_touch, today))}"
                            f"{', ' + _soft(catchup_words(row.catchup_days)) if row.catchup_days else ''})" for row in today_people[:30]) or "none yet"
    dates_line = "; ".join(f"{item['title']} ({_soft(item['when'])})" for item in
                           sorted((key_date_json(session, row, today) for row in key_dates(session)), key=lambda item: item["days_away"])[:8]) or "none"
    return (f"Life admin in the Quarters: {listed}. Home jobs: {home}. Home projects: {projects_line}. "
            f"Family and friends: {people_line}. Coming dates: {dates_line}. "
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


# ---------------------------------------------------------------- slice C: family and friends

CIRCLES = {"family": "Family", "friend": "Friends"}
CATCHUP = {0: "No rhythm", 7: "Every week", 14: "Every fortnight", 21: "Every 3 weeks", 30: "Every month",
           61: "Every 2 months", 91: "Every 3 months", 182: "Every 6 months"}
DATE_KINDS = {"birthday": "Birthday", "anniversary": "Anniversary", "other": "Other"}
DATE_WARN_DAYS = 14
GATHERING_WARN_DAYS = 2


def people(session: Session, circles: tuple[str, ...] | None = None) -> list[Person]:
    query = select(Person).where(Person.archived.is_(False))
    if circles:
        query = query.where(Person.circle.in_(circles))
    return list(session.exec(query.order_by(Person.name)).all())


def _person(session: Session, key) -> Person | None:
    """A person by id or by the phone's client_id (so a person made offline can be named before it syncs)."""
    text = str(key or "")
    row = session.get(Person, int(text)) if text.isdigit() else None
    return row or (session.exec(select(Person).where(Person.client_id == text)).first() if text else None)


def next_on(month: int, day: int, today: date) -> date:
    """The next time a yearly date comes round, today included. 29 Feb is the 28th in other years."""
    for year in (today.year, today.year + 1):
        found = date(year, month, min(day, calendar.monthrange(year, month)[1]))
        if found >= today:
            return found
    return found


def catchup_words(days: int) -> str:
    return CATCHUP.get(days) or (f"Every {days // 7} weeks" if days % 7 == 0 else f"Every {days} days")


def ago_words(day: date | None, today: date) -> str:
    if day is None:
        return "Not logged yet"
    gap = (today - day).days
    if gap <= 0:
        return "In touch today"
    if gap == 1:
        return "In touch yesterday"
    if gap < 14:
        return f"In touch {gap} days ago"
    if gap < 61:
        return f"In touch {gap // 7} weeks ago"
    return f"In touch {gap // 30} months ago"


def catchup_due(session: Session, row: Person, today: date) -> date | None:
    """When a catch-up is next due: the rhythm on from the last time in touch (or from when he added them)."""
    if row.catchup_days <= 0:
        return None
    start = row.last_in_touch or _today(session, row.created_at.replace(tzinfo=row.created_at.tzinfo or timezone.utc))
    return start + timedelta(days=row.catchup_days)


def birthday_of(session: Session, row: Person) -> KeyDate | None:
    return session.exec(select(KeyDate).where(KeyDate.person_id == row.id, KeyDate.kind == "birthday",
                                              KeyDate.archived.is_(False))).first()


def save_person(session: Session, data: dict, now: datetime | None = None) -> Person:
    """Marcus's own edit: name, circle, rhythm, notes, and (if given) the birthday and the gift ideas, in one save."""
    now = now or _now()
    row = _by_key(session, Person, data) or Person(client_id=_words(data.get("client_id"), 120), room=ROOM, created_at=now)
    name = _words(data.get("name"), 80)
    if not name and not row.name:
        raise ValueError("Give them a name")
    row.name = name or row.name
    if data.get("circle") in ("family", "friend", "partner", "child"):
        row.circle = data["circle"]
    if "relationship" in data:
        row.relationship = _words(data["relationship"], 60)
    if "catchup_days" in data:
        row.catchup_days = _int(data["catchup_days"], 0, 730, 0)
    if "last_in_touch" in data:
        row.last_in_touch = _date(data["last_in_touch"]) or row.last_in_touch
    if "notes" in data:
        row.notes = str(data["notes"] or "")[:1000].strip()
    row.updated_at = now
    session.add(row)
    session.commit()
    session.refresh(row)
    if "birthday" in data:
        _set_birthday(session, row, data["birthday"], now)
    if "gifts" in data and isinstance(data["gifts"], list):
        _set_gifts(session, row, data["gifts"], now)
    return row


def _set_birthday(session: Session, row: Person, value, now: datetime) -> None:
    """`value` is {month, day, year?} or None (no birthday). Keeps the one birthday row, so 'done this year' survives."""
    found = birthday_of(session, row)
    month = _int((value or {}).get("month"), 1, 12, None) if isinstance(value, dict) else None
    day = _int((value or {}).get("day"), 1, 31, None) if isinstance(value, dict) else None
    if month is None or day is None:
        if found is not None:
            found.archived, found.updated_at = True, now
            session.add(found)
            session.commit()
        return
    day = min(day, calendar.monthrange(2024, month)[1])
    found = found or KeyDate(person_id=row.id, kind="birthday", room=ROOM, created_at=now)
    found.month, found.day, found.updated_at = month, day, now
    found.year = _int(value.get("year"), 1900, 2100, None)
    session.add(found)
    session.commit()


def _set_gifts(session: Session, row: Person, gifts: list, now: datetime) -> None:
    """The person's gift ideas as the phone has them: new ones added, changed ones saved, missing ones hidden."""
    current = {gift.id: gift for gift in session.exec(select(GiftIdea).where(GiftIdea.person_id == row.id, GiftIdea.status != "removed")).all()}
    kept = set()
    for item in gifts[:60]:
        if not isinstance(item, dict):
            continue
        gift = current.get(item.get("id")) if item.get("id") else None
        if gift is None and item.get("client_id"):
            gift = session.exec(select(GiftIdea).where(GiftIdea.client_id == str(item["client_id"])[:120])).first()
        text = _words(item.get("text"), 200)
        if gift is None:
            if not text:
                continue
            gift = GiftIdea(person_id=row.id, client_id=_words(item.get("client_id"), 120), room=ROOM, created_at=now)
        gift.text = text or gift.text
        gift.price_cents = _cents(item.get("price_cents"))
        gift.link = str(item.get("link") or "").strip()[:500]
        if item.get("status") in ("idea", "bought", "given"):
            gift.status = item["status"]
        gift.updated_at = now
        session.add(gift)
        session.flush()
        kept.add(gift.id)
    for gift_id, gift in current.items():
        if gift_id not in kept:
            gift.status, gift.updated_at = "removed", now
            session.add(gift)
    session.commit()


def in_touch(session: Session, row: Person, day: date | None = None, now: datetime | None = None) -> Person:
    """'In touch today': the catch-up clock starts again. Never moves the date backwards."""
    day = day or _today(session, now)
    if row.last_in_touch is None or day > row.last_in_touch:
        row.last_in_touch = day
    row.updated_at = now or _now()
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def remove_person(session: Session, row: Person) -> None:
    now = _now()
    row.archived, row.updated_at = True, now
    session.add(row)
    for key_date in session.exec(select(KeyDate).where(KeyDate.person_id == row.id)).all():
        key_date.archived, key_date.updated_at = True, now
        session.add(key_date)
    session.commit()


def gifts_for(session: Session, person_id: int) -> list[GiftIdea]:
    return list(session.exec(select(GiftIdea).where(GiftIdea.person_id == person_id, GiftIdea.status != "removed")
                             .order_by(GiftIdea.status.desc(), GiftIdea.id)).all())


def gift_json(row: GiftIdea) -> dict:
    return {"id": row.id, "client_id": row.client_id, "text": row.text, "price_cents": row.price_cents, "link": row.link, "status": row.status}


def person_json(session: Session, row: Person, today: date) -> dict:
    due = catchup_due(session, row, today)
    birthday = birthday_of(session, row)
    return {"id": row.id, "client_id": row.client_id, "name": row.name, "circle": row.circle, "relationship": row.relationship,
            "catchup_days": row.catchup_days, "catchup": catchup_words(row.catchup_days),
            "last_in_touch": row.last_in_touch.isoformat() if row.last_in_touch else None,
            "in_touch": ago_words(row.last_in_touch, today), "catchup_due": bool(due and due <= today),
            "birthday": {"month": birthday.month, "day": birthday.day, "year": birthday.year} if birthday else None,
            "next_birthday": key_date_json(session, birthday, today)["when"] if birthday else "",
            "gifts": [gift_json(gift) for gift in gifts_for(session, row.id)], "notes": row.notes}


def key_dates(session: Session) -> list[KeyDate]:
    rows = session.exec(select(KeyDate).where(KeyDate.archived.is_(False))).all()
    alive = {row.id for row in people(session)}
    return [row for row in rows if row.person_id is None or row.person_id in alive]


def save_key_date(session: Session, data: dict, now: datetime | None = None) -> KeyDate:
    now = now or _now()
    row = _by_key(session, KeyDate, data) or KeyDate(client_id=_words(data.get("client_id"), 120), room=ROOM, created_at=now)
    if data.get("kind") in DATE_KINDS:
        row.kind = data["kind"]
    if "person" in data:
        person = _person(session, data["person"])
        row.person_id = person.id if person else None
    title = _words(data.get("title"), 160)
    if not title and not row.title and not row.person_id:
        raise ValueError("Say what the date is")
    row.title = title or row.title
    month, day = _int(data.get("month"), 1, 12, None), _int(data.get("day"), 1, 31, None)
    if month and day:
        row.month, row.day = month, min(day, calendar.monthrange(2024, month)[1])
    elif not row.id:
        raise ValueError("Pick the day")
    if "year" in data:
        row.year = _int(data["year"], 1900, 2100, None)
    if "warn_days" in data:
        row.warn_days = _int(data["warn_days"], 0, 90, DATE_WARN_DAYS)
    if "notes" in data:
        row.notes = str(data["notes"] or "")[:1000].strip()
    row.updated_at = now
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def key_date_title(session: Session, row: KeyDate) -> str:
    person = session.get(Person, row.person_id) if row.person_id else None
    if row.kind == "birthday" and person:
        return f"{person.name}'s birthday"
    if row.title:
        return row.title
    return f"{person.name}'s {DATE_KINDS.get(row.kind, 'day').lower()}" if person else DATE_KINDS.get(row.kind, "A date")


def key_date_json(session: Session, row: KeyDate, today: date) -> dict:
    upcoming = next_on(row.month, row.day, today)
    person = session.get(Person, row.person_id) if row.person_id else None
    turning = upcoming.year - row.year if row.year else None
    gap = (upcoming - today).days
    when = "Today" if gap == 0 else "Tomorrow" if gap == 1 else f"{upcoming:%A}" if gap < 7 else f"In {gap} days ({upcoming:%-d %b})"
    if turning and row.kind == "birthday":
        when += f" · turning {turning}"
    elif turning and row.kind == "anniversary":
        when += f" · {turning} years"
    return {"id": row.id, "client_id": row.client_id, "kind": row.kind, "title": key_date_title(session, row), "own_title": row.title,
            "person": str(row.person_id) if row.person_id else None, "person_name": person.name if person else "", "month": row.month, "day": row.day, "year": row.year,
            "warn_days": row.warn_days, "next": upcoming.isoformat(), "days_away": gap, "when": when,
            "done": row.done_year == upcoming.year, "gift_ideas": len([g for g in gifts_for(session, person.id) if g.status == "idea"]) if person else 0,
            "notes": row.notes}


def key_date_done(session: Session, row: KeyDate, now: datetime | None = None) -> KeyDate:
    """Handled for this year (card sent, gift sorted): it drops off the pressing list until next year."""
    row.done_year = next_on(row.month, row.day, _today(session, now)).year
    row.updated_at = now or _now()
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def gatherings(session: Session) -> list[Gathering]:
    return list(session.exec(select(Gathering).where(Gathering.archived.is_(False), Gathering.status != "cancelled")
                             .order_by(Gathering.on.desc(), Gathering.id.desc())).all())


def _guests(value) -> str:
    guests = []
    for item in value if isinstance(value, list) else []:
        name = _words((item or {}).get("name"), 80)
        if name:
            guests.append({"name": name, "bringing": _words(item.get("bringing"), 120)})
    return json.dumps(guests[:60])


def save_gathering(session: Session, data: dict, now: datetime | None = None) -> Gathering:
    now = now or _now()
    row = _by_key(session, Gathering, data) or Gathering(client_id=_words(data.get("client_id"), 120), room=ROOM, created_at=now)
    title = _words(data.get("title"), 160)
    if not title and not row.title:
        raise ValueError("Give it a name")
    row.title = title or row.title
    if "on" in data:
        row.on = _date(data["on"]) or row.on or _today(session, now)
    elif row.on is None:
        row.on = _today(session, now)
    if "at_time" in data:
        row.at_time = _time(data["at_time"])
    if "place" in data:
        row.place = _words(data["place"], 160)
    if "people" in data and isinstance(data["people"], list):
        ids = []
        for key in data["people"][:60]:
            person = _person(session, key)
            if person and person.id not in ids:
                ids.append(person.id)
        row.people = json.dumps(ids)
    if "guests" in data:
        row.guests = _guests(data["guests"])
    if "notes" in data:
        row.notes = str(data["notes"] or "")[:1000].strip()
    was = row.status
    if data.get("status") in ("planned", "done", "cancelled"):
        row.status = data["status"]
    row.updated_at = now
    session.add(row)
    session.commit()
    session.refresh(row)
    if row.status == "done" and was != "done":
        _touch_people(session, row, now)
    return row


def _touch_people(session: Session, row: Gathering, now: datetime) -> None:
    day = min(row.on or _today(session, now), _today(session, now))
    for person_id in json.loads(row.people or "[]"):
        person = session.get(Person, person_id)
        if person and not person.archived:
            in_touch(session, person, day, now)


def gathering_done(session: Session, row: Gathering, now: datetime | None = None) -> Gathering:
    """It happened: everyone in it counts as in touch that day."""
    now = now or _now()
    if row.status != "done":
        row.status, row.updated_at = "done", now
        session.add(row)
        session.commit()
        _touch_people(session, row, now)
    session.refresh(row)
    return row


def gathering_json(session: Session, row: Gathering, today: date) -> dict:
    ids = json.loads(row.people or "[]")
    names = [person.name for person in (session.get(Person, pid) for pid in ids) if person and not person.archived]
    return {"id": row.id, "client_id": row.client_id, "title": row.title, "on": row.on.isoformat() if row.on else None,
            "at_time": row.at_time, "place": row.place, "people": [str(pid) for pid in ids], "names": names, "guests": json.loads(row.guests or "[]"),
            "notes": row.notes, "status": row.status,
            "when": when_words(row.on, today, row.at_time) if row.on and row.status == "planned" and row.on >= today
            else (f"{row.on:%-d %b}" if row.on else "")}


def people_json(session: Session, today: date) -> dict:
    dates = sorted((key_date_json(session, row, today) for row in key_dates(session)), key=lambda item: (item["days_away"], item["title"]))
    rows = gatherings(session)
    planned = sorted((row for row in rows if row.status == "planned"), key=lambda row: (row.on or date.max, row.at_time))
    recent = [row for row in rows if row.status == "done"][:10]
    return {
        "people": [person_json(session, row, today) for row in people(session, ("family", "friend"))],
        "dates": dates,
        "gatherings": [gathering_json(session, row, today) for row in planned + recent],
        "catchup": [{"days": days, "label": label} for days, label in CATCHUP.items()],
        "date_kinds": [{"key": key, "label": label} for key, label in DATE_KINDS.items()],
    }


def people_pressing(session: Session, today: date) -> list[dict]:
    found = []
    for row in key_dates(session):
        upcoming = next_on(row.month, row.day, today)
        starts = upcoming - timedelta(days=row.warn_days)
        if starts <= today and row.done_year != upcoming.year:
            item = key_date_json(session, row, today)
            gifts = f"{item['gift_ideas']} gift idea{'s' if item['gift_ideas'] != 1 else ''}" if item["gift_ideas"] else ""
            found.append({"key": f"keydate-{row.id}", "section": "people", "kind": row.kind, "id": row.id, "title": item["title"],
                          "person": gifts, "due": upcoming.isoformat(), "when": item["when"], "overdue": False, "starts": starts.isoformat()})
    for row in people(session, ("family", "friend")):
        due = catchup_due(session, row, today)
        if due and due <= today:
            # A gentle nudge, never "overdue": friendship isn't a bill.
            found.append({"key": f"person-{row.id}", "section": "people", "kind": "catchup", "id": row.id,
                          "title": f"Catch up with {row.name}", "person": row.relationship, "due": due.isoformat(),
                          "when": ago_words(row.last_in_touch, today) if row.last_in_touch else catchup_words(row.catchup_days),
                          "overdue": False, "starts": due.isoformat()})
    for row in gatherings(session):
        if row.status == "planned" and row.on and today <= row.on <= today + timedelta(days=GATHERING_WARN_DAYS):
            found.append({"key": f"gathering-{row.id}", "section": "people", "kind": "gathering", "id": row.id, "title": row.title,
                          "person": row.place, "due": row.on.isoformat(), "when": when_words(row.on, today, row.at_time),
                          "overdue": False, "starts": (row.on - timedelta(days=GATHERING_WARN_DAYS)).isoformat()})
    return found
