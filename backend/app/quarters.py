"""The Quarters (Phase 5): home, family and life admin, in separate sections so none of it is overwhelming.

Slice A is life admin (renewals, appointments, enrolments, documents) and the pressing list: everything due soon
or overdue, in one list. Plain rules only. The top pressing item can take a Bridge slot, where the Bridge's own
scoring decides; Steward Hugo mentions a thing once on the day it starts pressing, inside the daily budget.
"""
from __future__ import annotations

import calendar
import json
from datetime import date, datetime, time, timedelta, timezone

from sqlmodel import Session, select

from . import day_context, habits, outfits, weather as weather_service
from .models import ActivityIdea, AdminItem, CalendarEvent, CrewMember, Gathering, GiftIdea, Goal, HomeJob, HomeProject, KeyDate, Milestone, Person, ProposedBlock, Routine, Room, ShoppingItem, Trip, TripItem, Warranty, WardrobeItem, WeatherCache, WishItem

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
    found += partner_pressing(session, today)
    found += trips_pressing(session, today)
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
        "partner": partner_json(session, today, now),
        "kids": kids_json(session, today, now),
        "trips": trips_json(session, today),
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
        label = {"people": "People", "partner": top["person"] or "Date night", "trips": "Trips"}.get(top["section"], label)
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
    if bits[0] == "datenight":
        log_date_night(session)
        return True
    if bits[0] == "breakday":
        plan_break_day(session)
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
            f"Family and friends: {people_line}. Coming dates: {dates_line}. {_partner_line(session, today)}{_kids_line(session, today)}{_trips_line(session, today)}"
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
    row = _by_key(session, Person, data)
    if row is None and data.get("circle") == "partner":
        row = partner(session)  # there's one of her
    row = row or Person(client_id=_words(data.get("client_id"), 120), room=ROOM, created_at=now)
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
    for field in ("datenight_days", "break_days"):
        if data.get(field) is not None:
            setattr(row, field, _int(data[field], 0, 365, 0))
    if "last_in_touch" in data:
        row.last_in_touch = _date(data["last_in_touch"]) or row.last_in_touch
    if data.get("school") is not None:
        row.school = _words(data["school"], 120)
    if data.get("school_info") is not None:
        row.school_info = str(data["school_info"] or "")[:1000].strip()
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
    for routine in session.exec(select(Routine).where(Routine.tags == f"child-{row.id}")).all():
        routine.active = False  # a child's routines stop showing on the Bridge too
        session.add(routine)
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
            "gifts": [gift_json(gift) for gift in gifts_for(session, row.id)], "notes": row.notes,
            "datenight_days": row.datenight_days, "break_days": row.break_days, "school": row.school, "school_info": row.school_info}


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


# ---------------------------------------------------------------- slice D: his wife

DATENIGHT = {0: "No rhythm", 7: "Every week", 14: "Every fortnight", 21: "Every 3 weeks", 30: "Every month"}
BREAK = {0: "No rhythm", 30: "Every month", 61: "Every 2 months", 91: "Every 3 months", 182: "Every 6 months"}
DATENIGHT_TAG, BREAKDAY_TAG = "datenight", "breakday"
EVENING = (time(18, 0), time(22, 0))  # a "free evening" has nothing booked in these hours
DATENIGHT_HOURS = (time(18, 30), time(21, 30))
BREAKDAY_HOURS = (time(9, 0), time(17, 0))
LOOKAHEAD_DAYS = 10
WET_RAIN_CHANCE, COLD_HIGH = 50, 14  # outdoor ideas wait for a dry, mild evening


def partner(session: Session) -> Person | None:
    return session.exec(select(Person).where(Person.circle == "partner", Person.archived.is_(False)).order_by(Person.id)).first()


def _local(session: Session, day: date, at: time) -> datetime:
    return datetime.combine(day, at, day_context.zone_for(session)).astimezone(timezone.utc)


def _created_day(session: Session, row) -> date:
    return _today(session, row.created_at.replace(tzinfo=row.created_at.tzinfo or timezone.utc))


def date_nights(session: Session, row: Person) -> list[Gathering]:
    """Date nights are get-togethers with her, tagged so; planned or done."""
    return [g for g in session.exec(select(Gathering).where(Gathering.tags == DATENIGHT_TAG, Gathering.archived.is_(False),
                                                             Gathering.status.in_(("planned", "done")))).all()
            if row.id in json.loads(g.people or "[]")]


def last_date_night(session: Session, row: Person, today: date) -> date | None:
    days = [g.on for g in date_nights(session, row) if g.on and g.status == "done" and g.on <= today]
    return max(days) if days else None


def date_night_due(session: Session, row: Person, today: date) -> date | None:
    """When the next date night is due: the rhythm on from the last one (or from when he set her up). None if one is
    already planned, or there's no rhythm."""
    if row.datenight_days <= 0 or any(g.status == "planned" and g.on and g.on >= today for g in date_nights(session, row)):
        return None
    return (last_date_night(session, row, today) or _created_day(session, row)) + timedelta(days=row.datenight_days)


def break_blocks(session: Session) -> list[ProposedBlock]:
    """Her break days, as ghost blocks waiting or accepted (a skipped one doesn't count)."""
    return list(session.exec(select(ProposedBlock).where(ProposedBlock.tags == BREAKDAY_TAG,
                                                         ProposedBlock.status.in_(("proposed", "approved")))
                             .order_by(ProposedBlock.start_at)).all())


def break_day_due(session: Session, row: Person, today: date) -> date | None:
    if row.break_days <= 0:
        return None
    zone = day_context.zone_for(session)
    days = [_aware(block.start_at).astimezone(zone).date() for block in break_blocks(session)]
    if any(day >= today for day in days):
        return None  # one is already planned
    last = max(days) if days else _created_day(session, row)
    return last + timedelta(days=row.break_days)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _busy(session: Session, start: datetime, end: datetime) -> bool:
    events = session.exec(select(CalendarEvent).where(CalendarEvent.start_at < end, CalendarEvent.end_at > start,
                                                      CalendarEvent.all_day.is_(False))).first()
    blocks = session.exec(select(ProposedBlock).where(ProposedBlock.start_at < end, ProposedBlock.end_at > start,
                                                      ProposedBlock.status.in_(("proposed", "approved")))).first()
    return events is not None or blocks is not None


def free_evenings(session: Session, now: datetime | None = None, days: int = LOOKAHEAD_DAYS) -> list[date]:
    """Evenings in the next ten days with nothing booked from 6 to 10 pm. Tonight counts until 5 pm."""
    now = now or _now()
    local = now.astimezone(day_context.zone_for(session))
    first = local.date() if local.hour < 17 else local.date() + timedelta(days=1)
    found = []
    for offset in range(days):
        day = first + timedelta(days=offset)
        if not _busy(session, _local(session, day, EVENING[0]), _local(session, day, EVENING[1])):
            found.append(day)
    return found


def best_evening(session: Session, now: datetime | None = None) -> date | None:
    """The first free Friday or Saturday evening if there is one this week or next, else the first free evening."""
    evenings = free_evenings(session, now)
    return next((day for day in evenings if day.isoweekday() in (5, 6)), evenings[0] if evenings else None)


def weather_on(session: Session, day: date) -> dict | None:
    row = session.exec(select(WeatherCache).where(WeatherCache.forecast_date == day.isoformat())).first()
    return json.loads(row.summary) if row else None


def outdoor_ok(summary: dict | None) -> bool | None:
    """True for a dry, mild day; False for wet or cold; None when there's no forecast yet."""
    if not summary:
        return None
    wet = (summary.get("rain_chance") or 0) >= WET_RAIN_CHANCE
    cold = summary.get("high") is not None and summary["high"] < COLD_HIGH
    return not (wet or cold)


def ideas(session: Session, for_whom: str) -> list[ActivityIdea]:
    return list(session.exec(select(ActivityIdea).where(ActivityIdea.for_whom == for_whom, ActivityIdea.archived.is_(False))
                             .order_by(ActivityIdea.text)).all())


def pick_ideas(session: Session, for_whom: str, day: date | None, count: int = 3) -> list[ActivityIdea]:
    """Plain rules: on a wet or cold day, indoor ones only; on a fine day, outdoor ones first; then the ones used
    least recently, so the list keeps rotating."""
    weather = outdoor_ok(weather_on(session, day)) if day else None
    rows = [row for row in ideas(session, for_whom) if not (weather is False and row.setting == "outdoor")]
    rows.sort(key=lambda row: (weather is True and row.setting == "indoor", row.last_used or date.min, row.id))
    return rows[:count]


def save_idea(session: Session, data: dict, now: datetime | None = None) -> ActivityIdea:
    now = now or _now()
    row = _by_key(session, ActivityIdea, data) or ActivityIdea(client_id=_words(data.get("client_id"), 120), room=ROOM, created_at=now)
    text = _words(data.get("text"), 160)
    if not text and not row.text:
        raise ValueError("Say what the idea is")
    row.text = text or row.text
    if data.get("for_whom") in ("date", "kids"):
        row.for_whom = data["for_whom"]
    if data.get("setting") in ("indoor", "outdoor", "either"):
        row.setting = data["setting"]
    if "cost" in data:
        row.cost = _int(data["cost"], 0, 3, 1)
    if "notes" in data:
        row.notes = str(data["notes"] or "")[:1000].strip()
    row.updated_at = now
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def idea_json(row: ActivityIdea) -> dict:
    return {"id": row.id, "client_id": row.client_id, "for_whom": row.for_whom, "text": row.text, "setting": row.setting,
            "cost": row.cost, "notes": row.notes, "last_used": row.last_used.isoformat() if row.last_used else None}


def _evening_words(day: date, today: date) -> str:
    return "Tonight" if day == today else "Tomorrow night" if day == today + timedelta(days=1) else f"{day:%A} night" \
        if (day - today).days < 7 else f"{day:%A %-d %b}"


def book_date_night(session: Session, day: date | None = None, idea_key: str | None = None, now: datetime | None = None) -> Gathering:
    """Marcus's own tap: a date night that evening. It becomes a ghost block he accepts in Navigation, and a planned
    get-together with her (so 'It happened' counts it). The idea moves to the back of the queue."""
    now = now or _now()
    row = partner(session)
    if row is None:
        raise ValueError("Add her first")
    if day is None:
        upcoming = [g for g in date_nights(session, row) if g.status == "planned" and g.on and g.on >= _today(session, now)]
        if upcoming:
            return min(upcoming, key=lambda g: g.on)  # one's already booked (or this is a repeat)
    day = day or best_evening(session, now)
    if day is None:
        raise ValueError("No free evening in the next ten days")
    idea = session.get(ActivityIdea, int(idea_key)) if idea_key and str(idea_key).isdigit() else None
    if idea is None and idea_key:
        idea = session.exec(select(ActivityIdea).where(ActivityIdea.client_id == str(idea_key))).first()
    title = f"Date night: {idea.text}" if idea else "Date night"
    same = next((g for g in date_nights(session, row) if g.on == day and g.status == "planned"), None)
    if same is not None:
        return same  # a repeat from the offline queue
    block = ProposedBlock(title=title[:240], start_at=_local(session, day, DATENIGHT_HOURS[0]), end_at=_local(session, day, DATENIGHT_HOURS[1]),
                          reason=f"Date night with {row.name}.", created_by=_steward_name(session), room=ROOM, track="life",
                          tags=DATENIGHT_TAG, source="rule:datenight")
    session.add(block)
    gathering = Gathering(title=title[:160], on=day, at_time=DATENIGHT_HOURS[0].strftime("%H:%M"), people=json.dumps([row.id]),
                          status="planned", room=ROOM, tags=DATENIGHT_TAG, created_at=now, updated_at=now)
    session.add(gathering)
    if idea is not None:
        idea.last_used, idea.updated_at = day, now
        session.add(idea)
    session.commit()
    session.refresh(gathering)
    return gathering


def log_date_night(session: Session, now: datetime | None = None) -> Gathering:
    """'We had one': a date night tonight, done. A planned one for today is ticked instead of adding another."""
    now = now or _now()
    row = partner(session)
    if row is None:
        raise ValueError("Add her first")
    today = _today(session, now)
    planned = next((g for g in date_nights(session, row) if g.on == today and g.status == "planned"), None)
    if planned is not None:
        return gathering_done(session, planned, now)
    done = next((g for g in date_nights(session, row) if g.on == today and g.status == "done"), None)
    if done is not None:
        return done
    gathering = Gathering(title="Date night", on=today, people=json.dumps([row.id]), status="done", room=ROOM,
                          tags=DATENIGHT_TAG, created_at=now, updated_at=now)
    session.add(gathering)
    session.commit()
    _touch_people(session, gathering, now)
    session.refresh(gathering)
    return gathering


def weekend_day(session: Session, today: date) -> date:
    """Her break day: the next Saturday or Sunday from tomorrow with nothing booked in the day, else next Saturday."""
    for offset in range(1, 22):
        day = today + timedelta(days=offset)
        if day.isoweekday() in (6, 7) and not _busy(session, _local(session, day, BREAKDAY_HOURS[0]), _local(session, day, BREAKDAY_HOURS[1])):
            return day
    return today + timedelta(days=(6 - today.isoweekday()) % 7 or 7)


def plan_break_day(session: Session, day: date | None = None, now: datetime | None = None) -> ProposedBlock:
    """Marcus's own tap: a break day for her, as a ghost block he confirms in Navigation (he has the day covered)."""
    now = now or _now()
    row = partner(session)
    if row is None:
        raise ValueError("Add her first")
    today = _today(session, now)
    day = day or weekend_day(session, today)
    zone = day_context.zone_for(session)
    same = next((block for block in break_blocks(session) if _aware(block.start_at).astimezone(zone).date() == day), None)
    if same is not None:
        return same
    block = ProposedBlock(title=f"Break day for {row.name}"[:240], start_at=_local(session, day, BREAKDAY_HOURS[0]),
                          end_at=_local(session, day, BREAKDAY_HOURS[1]),
                          reason=f"You've got the day covered so {row.name} gets a proper break.", created_by=_steward_name(session),
                          room=ROOM, track="life", tags=BREAKDAY_TAG, source="rule:breakday")
    session.add(block)
    session.commit()
    session.refresh(block)
    return block


def _steward_name(session: Session) -> str:
    member = session.exec(select(CrewMember).where(CrewMember.seat == "steward", CrewMember.active.is_(True))).first()
    return member.name if member else "Quarters"


def partner_json(session: Session, today: date, now: datetime | None = None) -> dict:
    row = partner(session)
    evening = best_evening(session, now)
    weather = weather_on(session, evening) if evening else None
    found = {"person": None, "datenight": [{"days": d, "label": l} for d, l in DATENIGHT.items()],
             "breaks": [{"days": d, "label": l} for d, l in BREAK.items()],
             "ideas": [idea_json(idea) for idea in ideas(session, "date")]}
    if row is None:
        return found
    last = last_date_night(session, row, today)
    planned = sorted((g for g in date_nights(session, row) if g.status == "planned" and g.on and g.on >= today), key=lambda g: g.on)
    due = date_night_due(session, row, today)
    zone = day_context.zone_for(session)
    upcoming_break = next((_aware(b.start_at).astimezone(zone).date() for b in break_blocks(session)
                           if _aware(b.start_at).astimezone(zone).date() >= today), None)
    past_breaks = [_aware(b.start_at).astimezone(zone).date() for b in break_blocks(session) if _aware(b.start_at).astimezone(zone).date() < today]
    break_due = break_day_due(session, row, today)
    found.update({
        "person": person_json(session, row, today),
        "datenight_days": row.datenight_days, "break_days": row.break_days,
        "last_date": last.isoformat() if last else None,
        "date_words": ("Last one " + ("today" if last == today else _soft(ago_words(last, today).replace("In touch ", "")))) if last else "No date night logged yet",
        "date_due": bool(due and due <= today),
        "planned": gathering_json(session, planned[0], today) if planned else None,
        "evening": {"date": evening.isoformat(), "words": _evening_words(evening, today), "weather": weather_line(weather),
                    "outdoor": outdoor_ok(weather)} if evening else None,
        "picks": [idea_json(idea) for idea in pick_ideas(session, "date", evening)],
        "break_planned": upcoming_break.isoformat() if upcoming_break else None,
        "break_words": (f"Planned for {upcoming_break:%A %-d %b}" if upcoming_break else
                        f"Last one {past_breaks[-1]:%-d %b}" if past_breaks else "No break day planned yet"),
        "break_due": bool(break_due and break_due <= today),
    })
    return found


def weather_line(summary: dict | None) -> str:
    if not summary:
        return "No forecast yet"
    bits = [summary.get("label") or ""]
    if summary.get("high") is not None:
        bits.append(f"{summary['high']}°")
    if summary.get("rain_chance"):
        bits.append(f"{summary['rain_chance']}% rain")
    return ", ".join(bit for bit in bits if bit)


def partner_pressing(session: Session, today: date) -> list[dict]:
    row = partner(session)
    if row is None:
        return []
    found = []
    due = date_night_due(session, row, today)
    if due and due <= today:
        last = last_date_night(session, row, today)
        found.append({"key": f"datenight-{row.id}", "section": "partner", "kind": "datenight", "id": row.id,
                      "title": "Plan a date night", "person": row.name, "due": due.isoformat(),
                      "when": ("Last one " + _soft(ago_words(last, today).replace("In touch ", ""))) if last else DATENIGHT.get(row.datenight_days, ""),
                      "overdue": False, "starts": due.isoformat()})
    due = break_day_due(session, row, today)
    if due and due <= today:
        found.append({"key": f"breakday-{row.id}", "section": "partner", "kind": "breakday", "id": row.id,
                      "title": f"Plan a break day for {row.name}", "person": "", "due": due.isoformat(),
                      "when": BREAK.get(row.break_days, ""), "overdue": False, "starts": due.isoformat()})
    return found


def _partner_line(session: Session, today: date) -> str:
    row = partner(session)
    if row is None:
        return ""
    info = partner_json(session, today)
    gifts = [gift.text for gift in gifts_for(session, row.id) if gift.status == "idea"]
    return (f"His wife {row.name}: {_soft(info['date_words'])}; {_soft(info['break_words'])}; "
            f"things she's mentioned: {', '.join(gifts[:10]) or 'none noted'}. ")


# ---------------------------------------------------------------- slice E: kids

CHILD_TAG = "child-{}"  # a kid's routine is an ordinary routine tagged with them
KIDS_DAY_HOURS = (9, 17)  # a kids' activity fits two free hours in here
KIDS_DAY_SPAN = 2
KIDS_LOOKAHEAD_DAYS = 8
KIDS_TODAY_UNTIL = 15  # today still counts until 3 pm


def children(session: Session) -> list[Person]:
    return people(session, ("child",))


def age_words(birthday: KeyDate | None, today: date) -> str:
    """'3 years old', or months for the first two years. Empty without a year."""
    if birthday is None or not birthday.year:
        return ""
    born = date(birthday.year, birthday.month, min(birthday.day, calendar.monthrange(birthday.year, birthday.month)[1]))
    months = (today.year - born.year) * 12 + today.month - born.month - (today.day < born.day)
    if months < 0:
        return ""
    if months < 24:
        return f"{months} month{'s' if months != 1 else ''} old"
    return f"{months // 12} years old"


def kid_routines(session: Session, row: Person) -> list[Routine]:
    return list(session.exec(select(Routine).where(Routine.tags == CHILD_TAG.format(row.id), Routine.active.is_(True))
                             .order_by(Routine.position, Routine.id)).all())


def tag_routine(session: Session, routine: Routine, child_key) -> Routine:
    """A routine saved from a child's card belongs to them (and to the Quarters); it still runs on the Bridge."""
    row = _person(session, child_key)
    if row is None or row.circle != "child":
        raise ValueError("Add the child first")
    routine.tags, routine.room = CHILD_TAG.format(row.id), ROOM
    session.add(routine)
    session.commit()
    session.refresh(routine)
    return routine


def milestones(session: Session, row: Person) -> list[Milestone]:
    rows = session.exec(select(Milestone).where(Milestone.person_id == row.id, Milestone.archived.is_(False))).all()
    return sorted(rows, key=lambda item: (item.on or date.min, item.id), reverse=True)


def save_milestone(session: Session, data: dict, now: datetime | None = None) -> Milestone:
    now = now or _now()
    row = _by_key(session, Milestone, data)
    if row is None:
        person = _person(session, data.get("person"))
        if person is None:
            raise ValueError("Say whose milestone it is")
        row = Milestone(client_id=_words(data.get("client_id"), 120), person_id=person.id, room=ROOM, created_at=now)
    title = _words(data.get("title"), 160)
    if not title and not row.title:
        raise ValueError("Say what happened")
    row.title = title or row.title
    if "on" in data:
        row.on = _date(data["on"])
    if "notes" in data:
        row.notes = str(data["notes"] or "")[:1000].strip()
    row.updated_at = now
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def milestone_json(row: Milestone, today: date) -> dict:
    when = ""
    if row.on:
        gap = (today - row.on).days
        ago = "today" if gap == 0 else "yesterday" if gap == 1 else f"{gap} days ago" if 1 < gap < 14 else \
            f"{gap // 7} weeks ago" if 0 < gap < 61 else f"{gap // 30} months ago" if 0 < gap < 730 else f"{gap // 365} years ago" if gap > 0 else ""
        when = f"{row.on:%-d %b %Y}" + (f" · {ago}" if ago else "")
    return {"id": row.id, "client_id": row.client_id, "person": str(row.person_id), "title": row.title,
            "on": row.on.isoformat() if row.on else None, "when": when, "notes": row.notes}


def kid_admin(session: Session, row: Person) -> list[AdminItem]:
    """Their appointments, enrolments and documents: life admin items for them by name."""
    name = row.name.casefold()
    return sorted((item for item in items(session) if item.person.strip().casefold() == name), key=_sort_key)


def _free_stretch(session: Session, day: date, from_hour: int) -> bool:
    start, end = max(from_hour, KIDS_DAY_HOURS[0]), KIDS_DAY_HOURS[1]
    return any(not _busy(session, _local(session, day, time(hour)), _local(session, day, time(hour + KIDS_DAY_SPAN)))
               for hour in range(start, end - KIDS_DAY_SPAN + 1))


def kids_day(session: Session, now: datetime | None = None) -> date | None:
    """The next day off (a weekend, or a day he said he isn't working) with two free hours between 9 and 5.
    Today counts until 3 pm, from the next hour."""
    now = now or _now()
    local = now.astimezone(day_context.zone_for(session))
    for offset in range(KIDS_LOOKAHEAD_DAYS):
        day = local.date() + timedelta(days=offset)
        if offset == 0 and local.hour >= KIDS_TODAY_UNTIL:
            continue
        if day.isoweekday() not in (6, 7) and day_context.works(session, day):
            continue
        if _free_stretch(session, day, local.hour + 1 if offset == 0 else KIDS_DAY_HOURS[0]):
            return day
    return None


def _day_words(day: date, today: date) -> str:
    return "Today" if day == today else "Tomorrow" if day == today + timedelta(days=1) else f"{day:%A}" \
        if (day - today).days < 7 else f"{day:%A %-d %b}"


def idea_used(session: Session, row: ActivityIdea, now: datetime | None = None) -> ActivityIdea:
    """'We did it': the idea goes to the back of the queue."""
    now = now or _now()
    row.last_used, row.updated_at = _today(session, now), now
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def kid_json(session: Session, row: Person, today: date) -> dict:
    return {**person_json(session, row, today), "age": age_words(birthday_of(session, row), today),
            "routines": [habits.routine_json(session, routine, today) for routine in kid_routines(session, row)],
            "milestones": [milestone_json(item, today) for item in milestones(session, row)],
            "admin": [item_json(item, today) for item in kid_admin(session, row)]}


def kids_json(session: Session, today: date, now: datetime | None = None) -> dict:
    day = kids_day(session, now)
    weather = weather_on(session, day) if day else None
    return {"children": [kid_json(session, row, today) for row in children(session)],
            "ideas": [idea_json(idea) for idea in ideas(session, "kids")],
            "day": {"date": day.isoformat(), "words": _day_words(day, today), "weather": weather_line(weather),
                    "outdoor": outdoor_ok(weather)} if day else None,
            "picks": [idea_json(idea) for idea in pick_ideas(session, "kids", day)]}


def _kids_line(session: Session, today: date) -> str:
    rows = children(session)
    if not rows:
        return ""
    bits = []
    for row in rows:
        age = age_words(birthday_of(session, row), today)
        latest = next(iter(milestones(session, row)), None)
        bits.append(f"{row.name}{' (' + age + ')' if age else ''}{', ' + row.school if row.school else ''}"
                    f"{', latest milestone: ' + latest.title if latest else ''}")
    return f"The kids: {'; '.join(bits)}. "


# ---------------------------------------------------------------- slice F: trips

BOOKINGS = ("Flights", "Stay", "Getting around", "Activities", "Travel insurance")
USUAL_PACKING = ("Phone charger", "Toothbrush and toothpaste", "Medication", "Wallet and ID", "Sleepwear", "Underwear and socks",
                 "Headphones", "Sunglasses")
TRIP_ITEM_KINDS = ("booking", "packing", "itinerary")
CLIMATES = {"hot": (24, 32), "warm": (19, 26), "mild": (13, 20), "cold": (3, 11)}  # feels-like while out: coldest, warmest
CLIMATE_WORDS = {"hot": "Hot", "warm": "Warm", "mild": "Mild", "cold": "Cold"}
WET_RAIN = 70
BOOK_WARN_DAYS = 30
PACK_WARN_DAYS = 2
TRIP_TAG = "trip"


def trips(session: Session) -> list[Trip]:
    rows = session.exec(select(Trip).where(Trip.archived.is_(False))).all()
    return sorted(rows, key=lambda row: (row.starts or date.max, row.id or 0))


def trip_items(session: Session, trip_id: int | None, kind: str | None = None) -> list[TripItem]:
    query = select(TripItem).where(TripItem.archived.is_(False), TripItem.trip_id == trip_id if trip_id is not None else TripItem.trip_id.is_(None))
    if kind:
        query = query.where(TripItem.kind == kind)
    rows = session.exec(query).all()
    return sorted(rows, key=lambda row: (row.on or date.min, row.at_time, row.sort, row.id or 0))


def _trip(session: Session, key) -> Trip | None:
    if key in (None, ""):
        return None
    key = str(key)
    row = session.get(Trip, int(key)) if key.isdigit() else None
    return row or session.exec(select(Trip).where(Trip.client_id == key)).first()


def trip_over(row: Trip, today: date) -> bool:
    return row.status in ("done", "cancelled") or bool(row.ends and row.ends < today) or bool(not row.ends and row.starts and row.starts < today)


def save_trip(session: Session, data: dict, now: datetime | None = None) -> Trip:
    now = now or _now()
    row = _by_key(session, Trip, data)
    fresh = row is None
    row = row or Trip(client_id=_words(data.get("client_id"), 120), room=ROOM, created_at=now)
    title = _words(data.get("title"), 160)
    if not title and not row.title:
        raise ValueError("Say where you're going")
    row.title = title or row.title
    if "place" in data:
        row.place = _words(data.get("place"), 160)
    if "starts" in data:
        row.starts = _date(data.get("starts"))
    if "ends" in data:
        row.ends = _date(data.get("ends"))
    if row.starts and row.ends and row.ends < row.starts:
        raise ValueError("The trip ends before it starts")
    if "budget_cents" in data:
        row.budget_cents = _cents(data.get("budget_cents"))
    if data.get("climate") in ("", *CLIMATES):
        row.climate = data["climate"]
    for name in ("wet", "near_home"):
        if name in data:
            setattr(row, name, bool(data[name]))
    if "notes" in data:
        row.notes = str(data["notes"] or "")[:2000].strip()
    if data.get("status") in ("planning", "done", "cancelled"):
        row.status = data["status"]
    row.updated_at = now
    session.add(row)
    session.commit()
    session.refresh(row)
    if fresh:
        for index, title in enumerate(BOOKINGS):
            session.add(TripItem(trip_id=row.id, kind="booking", title=title, sort=index, room=ROOM, created_at=now, updated_at=now, source="rule:trip"))
        session.commit()
    goal = session.get(Goal, row.goal_id) if row.goal_id else None
    if goal is not None and row.budget_cents and goal.target_value != row.budget_cents / 100:
        goal.target_value, goal.updated_at = row.budget_cents / 100, now
        session.add(goal)
        session.commit()
    return row


def save_trip_item(session: Session, data: dict, now: datetime | None = None) -> TripItem:
    now = now or _now()
    row = _by_key(session, TripItem, data)
    if row is None:
        kind = data.get("kind") if data.get("kind") in TRIP_ITEM_KINDS else "packing"
        trip = _trip(session, data.get("trip"))
        if trip is None and (kind != "packing" or data.get("trip")):
            raise ValueError("Add the trip first")
        siblings = trip_items(session, trip.id if trip else None, kind)
        row = TripItem(client_id=_words(data.get("client_id"), 120), trip_id=trip.id if trip else None, kind=kind, room=ROOM,
                       sort=max((item.sort for item in siblings), default=-1) + 1, created_at=now)
    title = _words(data.get("title"), 160)
    if not title and not row.title:
        raise ValueError("Say what it is")
    row.title = title or row.title
    if "done" in data:
        row.done = bool(data["done"])
    if "on" in data:
        row.on = _date(data.get("on"))
    if "at_time" in data:
        row.at_time = _time(data.get("at_time"))
    if "end_time" in data:
        row.end_time = _time(data.get("end_time"))
    if "place" in data:
        row.place = _words(data.get("place"), 160)
    if "cost_cents" in data:
        row.cost_cents = _cents(data.get("cost_cents"))
    if "ref" in data:
        row.ref = _words(data.get("ref"), 120)
    if "notes" in data:
        row.notes = str(data["notes"] or "")[:1000].strip()
    row.updated_at = now
    session.add(row)
    session.commit()
    session.refresh(row)
    if row.kind == "itinerary":
        sync_block(session, row, now)
    return row


def _drop_block(session: Session, row: TripItem, now: datetime) -> None:
    block = session.get(ProposedBlock, row.block_id) if row.block_id else None
    if block is not None and block.status == "proposed":
        block.status, block.updated_at = "rejected", now
        session.add(block)
    row.block_id = None


def sync_block(session: Session, row: TripItem, now: datetime | None = None) -> ProposedBlock | None:
    """An itinerary item with a day and a time is a ghost block Marcus confirms in Navigation. Changing the item moves a
    block that's still waiting; one he has confirmed is his and stays as it is."""
    now = now or _now()
    trip = session.get(Trip, row.trip_id) if row.trip_id else None
    block = session.get(ProposedBlock, row.block_id) if row.block_id else None
    if block is not None and block.status == "approved":
        return block
    if row.archived or not row.on or not row.at_time or trip is None or trip.archived:
        _drop_block(session, row, now)
        session.add(row)
        session.commit()
        return None
    start = _local(session, row.on, datetime.strptime(row.at_time, "%H:%M").time())
    end = _local(session, row.on, datetime.strptime(row.end_time, "%H:%M").time()) if row.end_time else start + timedelta(hours=1)
    if end <= start:
        end = start + timedelta(hours=1)
    title = f"{row.title} · {trip.title}"[:240]
    if block is None or block.status != "proposed":
        block = ProposedBlock(title=title, start_at=start, end_at=end, reason=f"From the {trip.title} itinerary.",
                              created_by=_steward_name(session), room=ROOM, track="life", tags=TRIP_TAG, source="rule:trip")
    block.title, block.start_at, block.end_at, block.updated_at = title, start, end, now
    session.add(block)
    session.commit()
    session.refresh(block)
    row.block_id = block.id
    session.add(row)
    session.commit()
    return block


def remove_trip_item(session: Session, row: TripItem, now: datetime | None = None) -> None:
    now = now or _now()
    row.archived, row.updated_at = True, now
    _drop_block(session, row, now)
    session.add(row)
    session.commit()


def remove_trip(session: Session, row: Trip, now: datetime | None = None) -> None:
    """Hide a trip; any itinerary blocks still waiting in Navigation go too. Its savings goal stays (it's money)."""
    now = now or _now()
    for item in trip_items(session, row.id, "itinerary"):
        _drop_block(session, item, now)
        session.add(item)
    row.archived, row.updated_at = True, now
    session.add(row)
    session.commit()


def tick_trip_item(session: Session, row: TripItem, done: bool | None = None, now: datetime | None = None) -> TripItem:
    row.done = (not row.done) if done is None else done
    row.updated_at = now or _now()
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def trip_goal(session: Session, row: Trip) -> Goal:
    """Marcus's own tap: a savings goal in the Vault for the trip's budget. Made once; he fills it in."""
    goal = session.get(Goal, row.goal_id) if row.goal_id else None
    if goal is not None:
        return goal
    if not row.budget_cents:
        raise ValueError("Add a budget first")
    goal = Goal(title=f"Trip: {row.title}"[:200], area="money", metric_label="$ saved", target_value=row.budget_cents / 100,
                current_value=0.0, target_date=row.starts, why="From the Quarters trips.", room="vault", track="life", source="phone")
    session.add(goal)
    session.commit()
    session.refresh(goal)
    row.goal_id, row.updated_at = goal.id, _now()
    session.add(row)
    session.commit()
    return goal


def _add_packing(session: Session, row: Trip, titles: list[str], source: str, now: datetime) -> int:
    have = {item.title.lower() for item in trip_items(session, row.id, "packing")}
    sort = max((item.sort for item in trip_items(session, row.id, "packing")), default=-1)
    added = 0
    for title in titles:
        title = _words(title, 160)
        if title and title.lower() not in have:
            sort += 1
            have.add(title.lower())
            session.add(TripItem(trip_id=row.id, kind="packing", title=title, sort=sort, room=ROOM, created_at=now, updated_at=now, source=source))
            added += 1
    session.commit()
    return added


def usual_packing(session: Session) -> list[str]:
    return [item.title for item in trip_items(session, None, "packing")] or list(USUAL_PACKING)


def pack_usual(session: Session, row: Trip, now: datetime | None = None) -> int:
    """Add Marcus's usual packing list (his own, once he has saved one) to a trip, skipping what's already there."""
    return _add_packing(session, row, usual_packing(session), "rule:usual", now or _now())


def save_usual(session: Session, row: Trip, now: datetime | None = None) -> list[str]:
    """Make this trip's packing list the usual one for next time."""
    now = now or _now()
    titles = [item.title for item in trip_items(session, row.id, "packing")]
    if not titles:
        raise ValueError("Add something to pack first")
    for item in trip_items(session, None, "packing"):
        item.archived, item.updated_at = True, now
        session.add(item)
    for index, title in enumerate(titles):
        session.add(TripItem(trip_id=None, kind="packing", title=title, sort=index, room=ROOM, created_at=now, updated_at=now))
    session.commit()
    return titles


def trip_forecast(session: Session, row: Trip, today: date) -> tuple[dict | None, str]:
    """What the Stylist dresses for: the home forecast for a trip near home once it's in range, else the climate Marcus
    picked, else just the season. Nothing about the destination is sent anywhere."""
    day = max(row.starts or today, today)
    if row.near_home:
        summary = weather_on(session, day)
        if summary and summary.get("coldest_out") is not None:
            return summary, "forecast"
    if row.climate in CLIMATES:
        cold, warm = CLIMATES[row.climate]
        return {"coldest_out": cold, "warmest_out": warm, "rain_out": WET_RAIN if row.wet else 0}, "climate"
    if row.wet:
        return {"rain_out": WET_RAIN}, "climate"
    return None, "season"


def trip_outfit(session: Session, row: Trip, today: date) -> dict | None:
    """The Stylist's pick for the trip, to pack. Only while the Wardrobe is on and the trip is still ahead."""
    if trip_over(row, today) or not outfits._room_on(session):
        return None
    forecast, basis = trip_forecast(session, row, today)
    day = max(row.starts or today, today)
    try:
        result = outfits.build(session, day, forecast, weather_service.season_for(day))
    except Exception:  # the Wardrobe is optional here: a hiccup there never breaks the Quarters
        return None
    pick = result.get("pick")
    if not pick:
        return None
    words = {"forecast": weather_line(forecast), "climate": " and ".join(bit for bit in (CLIMATE_WORDS.get(row.climate, ""), "wet" if row.wet else "") if bit),
             "season": f"{weather_service.season_for(day).title()} at home"}[basis]
    return {"basis": basis, "words": words, "reason": pick.get("reason", ""), "warnings": pick.get("warnings", []),
            "pieces": [{"id": piece["item"]["id"], "name": piece["item"]["name"], "slot": piece["slot_label"]} for piece in pick["pieces"]]}


def pack_outfit(session: Session, row: Trip, item_ids: list[int], now: datetime | None = None) -> int:
    names = [item.name or "Outfit piece" for item in (session.get(WardrobeItem, int(key)) for key in item_ids) if item is not None]
    return _add_packing(session, row, names, "rule:stylist", now or _now())


def trip_when(row: Trip, today: date) -> str:
    if row.status == "cancelled":
        return "Cancelled"
    if not row.starts:
        return "No dates yet"
    if trip_over(row, today):
        return f"{row.starts.day} {row.starts.strftime('%b %Y')}"
    if row.starts == today:
        return "Starts today" if row.ends and row.ends > today else "Today"
    if row.starts < today:
        return "On now" if row.ends and row.ends > today else "Last day"
    days = (row.starts - today).days
    return "Tomorrow" if days == 1 else f"In {days} days" if days < 60 else f"{row.starts.day} {row.starts.strftime('%b %Y')}"


def trip_item_json(session: Session, row: TripItem) -> dict:
    block = session.get(ProposedBlock, row.block_id) if row.block_id else None
    return {"id": row.id, "client_id": row.client_id, "trip_id": row.trip_id, "kind": row.kind, "title": row.title, "done": row.done,
            "on": row.on.isoformat() if row.on else None, "at_time": row.at_time, "end_time": row.end_time, "place": row.place,
            "cost_cents": row.cost_cents, "ref": row.ref, "notes": row.notes,
            "block": block.status if block is not None and block.status in ("proposed", "approved") else None}


def trip_json(session: Session, row: Trip, today: date) -> dict:
    goal = session.get(Goal, row.goal_id) if row.goal_id else None
    rows = {kind: trip_items(session, row.id, kind) for kind in TRIP_ITEM_KINDS}
    nights = (row.ends - row.starts).days if row.starts and row.ends else None
    return {"id": row.id, "client_id": row.client_id, "title": row.title, "place": row.place,
            "starts": row.starts.isoformat() if row.starts else None, "ends": row.ends.isoformat() if row.ends else None,
            "nights": nights, "when": trip_when(row, today), "over": trip_over(row, today),
            "budget_cents": row.budget_cents, "goal_id": row.goal_id, "saved_cents": round((goal.current_value or 0) * 100) if goal else None,
            "climate": row.climate, "wet": row.wet, "near_home": row.near_home, "notes": row.notes, "status": row.status,
            "spent_cents": sum(item.cost_cents or 0 for item in rows["booking"] + rows["itinerary"]),
            "bookings": [trip_item_json(session, item) for item in rows["booking"]],
            "packing": [trip_item_json(session, item) for item in rows["packing"]],
            "itinerary": [trip_item_json(session, item) for item in rows["itinerary"]],
            "outfit": trip_outfit(session, row, today)}


def trips_json(session: Session, today: date) -> dict:
    rows = trips(session)
    ahead = [row for row in rows if not trip_over(row, today)]
    past = sorted((row for row in rows if trip_over(row, today)), key=lambda row: row.starts or date.min, reverse=True)[:6]
    return {"trips": [trip_json(session, row, today) for row in ahead], "past": [trip_json(session, row, today) for row in past],
            "usual": usual_packing(session),
            "climates": [{"key": key, "label": label} for key, label in CLIMATE_WORDS.items()]}


def trips_pressing(session: Session, today: date) -> list[dict]:
    """Bookings still open in the month before a trip, and packing in the last two days. Gentle: never overdue."""
    found = []
    for row in trips(session):
        if trip_over(row, today) or not row.starts or row.starts < today:
            continue
        days = (row.starts - today).days
        when = "Tomorrow" if days == 1 else "Today" if days == 0 else f"In {days} days"
        open_bookings = [item for item in trip_items(session, row.id, "booking") if not item.done]
        if open_bookings and days <= BOOK_WARN_DAYS:
            title = (f"Book {open_bookings[0].title.lower()} for {row.title}" if len(open_bookings) == 1
                     else f"{len(open_bookings)} bookings left for {row.title}")
            starts = row.starts - timedelta(days=BOOK_WARN_DAYS)
            found.append({"key": f"trip-{row.id}", "section": "trips", "kind": "trip", "id": row.id, "title": title, "person": "",
                          "due": row.starts.isoformat(), "when": when, "overdue": False, "starts": starts.isoformat()})
        packing = trip_items(session, row.id, "packing")
        if days <= PACK_WARN_DAYS and (not packing or any(not item.done for item in packing)):
            left = sum(not item.done for item in packing)
            starts = row.starts - timedelta(days=PACK_WARN_DAYS)
            found.append({"key": f"packing-{row.id}", "section": "trips", "kind": "packing", "id": row.id, "title": f"Pack for {row.title}",
                          "person": "", "due": row.starts.isoformat(),
                          "when": f"{when} · {left} to pack" if packing else when, "overdue": False, "starts": starts.isoformat()})
    return found


def _trips_line(session: Session, today: date) -> str:
    rows = [row for row in trips(session) if not trip_over(row, today)]
    if not rows:
        return ""
    bits = []
    for row in rows[:4]:
        open_bookings = [item.title for item in trip_items(session, row.id, "booking") if not item.done]
        bits.append(f"{row.title}{' to ' + row.place if row.place and row.place != row.title else ''} ({_soft(trip_when(row, today))}"
                    f"{', still to book: ' + ', '.join(open_bookings) if open_bookings else ', all booked'})")
    return f"Trips: {'; '.join(bits)}. "
