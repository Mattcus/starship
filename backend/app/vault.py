"""The Vault (Phase 2, slice F): where the money comes from, what's owed, and what to put aside for tax.

Plain rules run all of it (core principle 1); there is no AI here.
- Income streams are rows Marcus adds, edits, reorders, pauses or removes. The starting set has no amounts:
  screens say "not set yet" until he fills them in. Removing one hides it; its payments keep their history.
- Payments (received income) are logged against a stream, and a project when there is one. They feed the existing
  money tally. The Day Job's salary is not logged: the Vault uses the monthly amount Marcus sets, and the tally,
  the freedom maths and the tax set-aside stay about income outside the day job.
- Invoices show as draft, sent, due soon, overdue or paid. Marking one paid logs the payment. An overdue invoice
  offers a "chase" on the Bridge, through the Bridge's normal scoring and budget, at most once a week per invoice.
- Tax set-aside: a percentage Marcus sets. Each payment shows how much to put aside, and the Vault keeps the running
  total for the financial year (from 1 July).

ReceivedIncome and Invoice must name a project, so a stream with no project of its own gets a quiet home project
(archived, in the Vault, tagged income-stream) the first time money is logged against it. It never shows in the Studio
and never competes for the objective; in the web app's money tally it shows the stream's earnings by name.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlmodel import Session, select

from . import crew_life, path, quests
from .models import CrewMember, FinancialProfile, IncomeStream, Invoice, Project, ReceivedIncome, Room

ROOM = "vault"
SEAT = "quartermaster"
HOLDER_TAG = "income-stream"
KINDS = {"salary": "Salary", "hourly": "Hourly", "commission": "Commission", "other": "Other"}
TRACKS = {"day_job": "Day job", "creative": "Outside the day job"}
STREAM_STATES = ("active", "paused", "removed")
RECEIPT_KINDS = {"payment": "Payment", "deposit": "Deposit", "milestone": "Milestone", "royalty": "Royalty",
                 "product_sale": "Product sale", "other": "Other"}
DUE_SOON_DAYS = 7
CHASE_EVERY_DAYS = 7
PAID_LATELY_DAYS = 60
RECENT_PAYMENTS = 15

# The starting set from the Phase 2 spec. No amounts: Marcus adds them himself on the phone.
STARTER_STREAMS = (
    {"name": "Day Job", "kind": "salary", "track": "day_job", "note": "BRX salary"},
    {"name": "Aspect Visuals", "kind": "hourly", "track": "creative", "note": ""},
    {"name": "Freelance", "kind": "commission", "track": "creative", "note": ""},
    {"name": "Flammington Studios", "kind": "other", "track": "creative", "note": ""},
    {"name": "Games and creative earnings", "kind": "other", "track": "creative", "note": "Sales, royalties and the like"},
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def money(cents: int) -> str:
    return f"${cents / 100:,.0f}" if cents % 100 == 0 or abs(cents) >= 100_000 else f"${cents / 100:,.2f}"


# ---------------------------------------------------------------- set-up

def seed(session: Session) -> list[str]:
    """Add the starting streams once. The Day Job stream points at the day-job project, if there is one."""
    if session.exec(select(IncomeStream.id)).first() is not None:
        return []
    day_job = session.exec(select(Project).where(Project.is_day_job.is_(True)).order_by(Project.id)).first()
    for position, starter in enumerate(STARTER_STREAMS):
        session.add(IncomeStream(**starter, position=position, room=ROOM, source="seed",
                                 project_id=day_job.id if day_job and starter["track"] == "day_job" else None))
    session.commit()
    return [starter["name"] for starter in STARTER_STREAMS]


def quartermaster(session: Session) -> CrewMember | None:
    room = session.get(Room, ROOM)
    member = session.get(CrewMember, room.crew_member_id) if room and room.crew_member_id else None
    if member is None or not member.active:
        member = session.exec(select(CrewMember).where(CrewMember.seat == SEAT, CrewMember.active.is_(True))).first()
    return member


# ---------------------------------------------------------------- streams

def streams(session: Session, include_removed: bool = False) -> list[IncomeStream]:
    query = select(IncomeStream).order_by(IncomeStream.position, IncomeStream.id)
    if not include_removed:
        query = query.where(IncomeStream.status != "removed")
    return list(session.exec(query).all())


def _check_stream(values: dict) -> None:
    if "name" in values and not str(values["name"] or "").strip():
        raise ValueError("Give the stream a name.")
    if "kind" in values and values["kind"] not in KINDS:
        raise ValueError("Choose salary, hourly, commission or other.")
    if "track" in values and values["track"] not in TRACKS:
        raise ValueError("Choose day job or outside the day job.")
    if "status" in values and values["status"] not in STREAM_STATES:
        raise ValueError("Choose active, paused or removed.")
    for key in ("expected_monthly_cents", "rate_cents"):
        if values.get(key) is not None and values[key] < 0:
            raise ValueError("Amounts can't be negative.")


def add_stream(session: Session, name: str, kind: str = "other", track: str = "creative", expected_monthly_cents: int | None = None,
               rate_cents: int | None = None, note: str = "", client_id: str = "") -> IncomeStream:
    if client_id:
        existing = session.exec(select(IncomeStream).where(IncomeStream.client_id == client_id)).first()
        if existing:
            return existing
    _check_stream({"name": name, "kind": kind, "track": track, "expected_monthly_cents": expected_monthly_cents, "rate_cents": rate_cents})
    last = session.exec(select(IncomeStream).order_by(IncomeStream.position.desc())).first()
    stream = IncomeStream(name=name.strip()[:80], kind=kind, track=track, expected_monthly_cents=expected_monthly_cents,
                          rate_cents=rate_cents, note=note.strip()[:300], position=(last.position + 1) if last else 0,
                          client_id=client_id, room=ROOM)
    session.add(stream)
    session.commit()
    session.refresh(stream)
    return stream


def edit_stream(session: Session, stream: IncomeStream, changes: dict) -> IncomeStream:
    """Change, pause, bring back or remove (hide) a stream. An amount sent as null goes back to "not set yet"."""
    _check_stream(changes)
    for key in ("name", "kind", "track", "note", "status"):
        if changes.get(key) is not None:
            value = changes[key].strip() if key in ("name", "note") else changes[key]
            setattr(stream, key, value[:80] if key == "name" else value[:300] if key == "note" else value)
    for key in ("expected_monthly_cents", "rate_cents"):
        if key in changes:
            setattr(stream, key, changes[key])
    stream.updated_at = _now()
    session.add(stream)
    holder = session.get(Project, stream.project_id) if stream.project_id else None
    if holder is not None and HOLDER_TAG in (holder.tags or "").split(","):
        holder.title, holder.track, holder.updated_at = stream.name, stream.track, _now()
        session.add(holder)
    session.commit()
    session.refresh(stream)
    return stream


def reorder(session: Session, ids: list[int]) -> None:
    rows = {row.id: row for row in streams(session, include_removed=True)}
    order = [rows[item] for item in ids if item in rows] + [row for row in rows.values() if row.id not in set(ids)]
    for position, row in enumerate(order):
        if row.position != position:
            row.position, row.updated_at = position, _now()
            session.add(row)
    session.commit()


def home_project(session: Session, stream: IncomeStream) -> int:
    """The project a stream's money is kept against, made the first time it's needed."""
    if stream.project_id and session.get(Project, stream.project_id) is not None:
        return stream.project_id
    holder = Project(title=stream.name[:160], description=f"Holds payments for the {stream.name} income stream. Made by the Vault.",
                     status="archived", room=ROOM, track=stream.track, tags=HOLDER_TAG, source="rule:income_stream")
    session.add(holder)
    session.flush()
    stream.project_id = holder.id
    session.add(stream)
    return holder.id


def _holders(session: Session) -> set[int]:
    return {row.id for row in session.exec(select(Project).where(Project.tags == HOLDER_TAG)).all()}


def _stream_for_money(session: Session, stream_id: int | None) -> IncomeStream:
    stream = session.get(IncomeStream, stream_id) if stream_id else None
    if stream is None:
        raise LookupError("Choose an income stream.")
    if stream.track == "day_job":
        raise ValueError("Your salary isn't logged here. The Vault uses the monthly amount you set for the Day Job.")
    return stream


def _project(session: Session, project_id: int | None) -> int | None:
    if project_id is None:
        return None
    if session.get(Project, project_id) is None:
        raise LookupError("That project isn't on the ship.")
    return project_id


# ---------------------------------------------------------------- payments

def log_payment(session: Session, stream_id: int, amount_cents: int, received_on: date, project_id: int | None = None,
                kind: str = "payment", note: str = "", client_id: str = "") -> ReceivedIncome:
    """Log money received. Resending the same phone id returns the one already saved."""
    if client_id:
        existing = session.exec(select(ReceivedIncome).where(ReceivedIncome.client_id == client_id)).first()
        if existing:
            return existing
    if amount_cents <= 0:
        raise ValueError("Enter how much came in.")
    if kind not in RECEIPT_KINDS:
        raise ValueError("Choose payment, deposit, milestone, royalty, product sale or other.")
    stream = _stream_for_money(session, stream_id)
    project = _project(session, project_id) or home_project(session, stream)
    row = ReceivedIncome(project_id=project, stream_id=stream.id, amount_cents=amount_cents, received_on=received_on,
                         receipt_type=kind, note=note.strip()[:300], client_id=client_id, room=ROOM, track=stream.track, source="phone")
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def edit_payment(session: Session, row: ReceivedIncome, changes: dict) -> ReceivedIncome:
    if changes.get("amount_cents") is not None:
        if changes["amount_cents"] <= 0:
            raise ValueError("Enter how much came in.")
        row.amount_cents = changes["amount_cents"]
    if changes.get("received_on") is not None:
        row.received_on = changes["received_on"]
    if changes.get("note") is not None:
        row.note = changes["note"].strip()[:300]
    if changes.get("kind") is not None:
        if changes["kind"] not in RECEIPT_KINDS:
            raise ValueError("Choose payment, deposit, milestone, royalty, product sale or other.")
        row.receipt_type = changes["kind"]
    if changes.get("stream_id") is not None and changes["stream_id"] != row.stream_id:
        stream = _stream_for_money(session, changes["stream_id"])
        holders = _holders(session)
        row.stream_id, row.track = stream.id, stream.track
        if row.project_id in holders:
            row.project_id = home_project(session, stream)
    if "project_id" in changes:
        stream = session.get(IncomeStream, row.stream_id) if row.stream_id else None
        row.project_id = _project(session, changes["project_id"]) or (home_project(session, stream) if stream else row.project_id)
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def remove_payment(session: Session, row: ReceivedIncome) -> None:
    """Take back a payment logged by mistake. One that came from a paid invoice is undone from the invoice instead."""
    if session.exec(select(Invoice).where(Invoice.paid_income_id == row.id)).first() is not None:
        raise ValueError("This came from a paid invoice. Open the invoice and mark it unpaid instead.")
    session.delete(row)
    session.commit()


# ---------------------------------------------------------------- invoices

INVOICE_STATES = ("draft", "sent", "cancelled")


def invoice_state(row: Invoice, today: date) -> str:
    """draft, sent, due_soon, overdue, paid or cancelled."""
    if row.status != "sent":
        return row.status
    if row.due_on and row.due_on < today:
        return "overdue"
    if row.due_on and (row.due_on - today).days <= DUE_SOON_DAYS:
        return "due_soon"
    return "sent"


def add_invoice(session: Session, stream_id: int, title: str, amount_cents: int, due_on: date | None = None,
                issued_on: date | None = None, project_id: int | None = None, status: str = "sent", note: str = "",
                client_id: str = "") -> Invoice:
    if client_id:
        existing = session.exec(select(Invoice).where(Invoice.client_id == client_id)).first()
        if existing:
            return existing
    if not title.strip():
        raise ValueError("Give the invoice a title.")
    if amount_cents <= 0:
        raise ValueError("Enter the invoice amount.")
    if status not in ("draft", "sent"):
        raise ValueError("A new invoice is a draft or sent.")
    stream = _stream_for_money(session, stream_id)
    project = _project(session, project_id) or home_project(session, stream)
    row = Invoice(project_id=project, stream_id=stream.id, title=title.strip()[:200], amount_cents=amount_cents, due_on=due_on,
                  issued_on=issued_on or (crew_life.local_today(session) if status == "sent" else None), status=status,
                  note=note.strip()[:500], client_id=client_id, room=ROOM, track=stream.track, source="phone")
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def edit_invoice(session: Session, row: Invoice, changes: dict) -> Invoice:
    if changes.get("status") is not None:
        if changes["status"] not in INVOICE_STATES:
            raise ValueError("An invoice can be a draft, sent or cancelled. Use 'Mark paid' when the money arrives.")
        if row.status == "paid":
            raise ValueError("This invoice is paid. Mark it unpaid first.")
        if changes["status"] == "sent" and row.status == "draft" and row.issued_on is None:
            row.issued_on = crew_life.local_today(session)
        if changes["status"] == "cancelled" and row.status != "cancelled":
            from . import paid_work
            paid_work.release(session, row)
        row.status = changes["status"]
    if changes.get("title") is not None:
        if not changes["title"].strip():
            raise ValueError("Give the invoice a title.")
        row.title = changes["title"].strip()[:200]
    if changes.get("amount_cents") is not None:
        if changes["amount_cents"] <= 0:
            raise ValueError("Enter the invoice amount.")
        row.amount_cents = changes["amount_cents"]
        income = session.get(ReceivedIncome, row.paid_income_id) if row.paid_income_id else None
        if income is not None:
            income.amount_cents = row.amount_cents
            session.add(income)
    for key in ("due_on", "issued_on"):
        if key in changes:
            setattr(row, key, changes[key])
    if changes.get("note") is not None:
        row.note = changes["note"].strip()[:500]
    if changes.get("stream_id") is not None and changes["stream_id"] != row.stream_id:
        stream = _stream_for_money(session, changes["stream_id"])
        if row.project_id in _holders(session):
            row.project_id = home_project(session, stream)
        row.stream_id, row.track = stream.id, stream.track
    row.updated_at = _now()
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def mark_paid(session: Session, row: Invoice, received_on: date) -> Invoice:
    """Close the invoice and log the payment against its stream. Marking it paid twice changes nothing."""
    if row.status == "paid":
        return row
    income = ReceivedIncome(project_id=row.project_id, stream_id=row.stream_id, amount_cents=row.amount_cents, received_on=received_on,
                            receipt_type="milestone" if row.kind == "milestone" else "payment", note=f"Invoice: {row.title}", room=ROOM, track=row.track or "creative", source="phone")
    session.add(income)
    session.flush()
    row.status, row.paid_income_id, row.updated_at = "paid", income.id, _now()
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def mark_unpaid(session: Session, row: Invoice) -> Invoice:
    """Undo a "paid" tapped by mistake: the invoice goes back to sent and its payment comes off the tally."""
    if row.status != "paid":
        return row
    income = session.get(ReceivedIncome, row.paid_income_id) if row.paid_income_id else None
    row.status, row.paid_income_id, row.updated_at = "sent", None, _now()
    session.add(row)
    session.flush()
    if income is not None:
        session.delete(income)
    session.commit()
    session.refresh(row)
    return row


def chased(session: Session, row: Invoice) -> Invoice:
    """Marcus chased it: no chase suggestion for another week."""
    row.chased_on, row.updated_at = crew_life.local_today(session), _now()
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def chase_candidates(session: Session, today: date) -> list[dict]:
    """Bridge suggestions for overdue invoices. The Bridge's scoring and budget decide if any show."""
    found = []
    rows = [row for row in session.exec(select(Invoice).where(Invoice.status == "sent")).all()
            if row.due_on and row.due_on < today and (row.chased_on is None or (today - row.chased_on).days >= CHASE_EVERY_DAYS)]
    rows.sort(key=lambda row: row.due_on)
    for row in rows[:2]:
        late = (today - row.due_on).days
        project = session.get(Project, row.project_id)
        found.append({"key": f"chase-{row.id}-{(row.chased_on or row.due_on).isoformat()}", "kind": "chase", "track": "creative",
                      "base": 55.0 + min(15.0, late * 1.0), "title": f"Chase: {row.title}",
                      "detail": f"{money(row.amount_cents)} · {late} day{'s' if late != 1 else ''} overdue"
                                + (f" · {row.chased_on:%-d %b} last chased" if row.chased_on else "")
                                + (f" · {project.title}" if project and HOLDER_TAG not in (project.tags or "") else ""),
                      "room": ROOM, "invoice_id": row.id, "bonus": 0.0})
    return found


# ---------------------------------------------------------------- tax set-aside

def financial_year_start(today: date) -> date:
    return date(today.year if today.month >= 7 else today.year - 1, 7, 1)


def tax_percent(session: Session) -> float | None:
    profile = session.get(FinancialProfile, 1)
    return profile.tax_set_aside_percent if profile else None


def set_tax_percent(session: Session, percent: float | None) -> None:
    if percent is not None and not 0 <= percent <= 60:
        raise ValueError("Choose a percentage between 0 and 60.")
    profile = session.get(FinancialProfile, 1) or FinancialProfile(id=1)
    profile.tax_set_aside_percent, profile.updated_at = percent, _now()
    session.add(profile)
    session.commit()


def set_aside(cents: int, percent: float | None) -> int | None:
    return round(cents * percent / 100) if percent else None


# ---------------------------------------------------------------- the screen

def _outside(rows: list[ReceivedIncome]) -> list[ReceivedIncome]:
    return [row for row in rows if row.track != "day_job"]


def stream_json(row: IncomeStream, receipts: list[ReceivedIncome], today: date) -> dict:
    mine = [item for item in receipts if item.stream_id == row.id]
    month = today.replace(day=1)
    return {"id": row.id, "name": row.name, "kind": row.kind, "kind_label": KINDS.get(row.kind, "Other"), "track": row.track,
            "expected_monthly_cents": row.expected_monthly_cents, "rate_cents": row.rate_cents, "note": row.note,
            "status": row.status, "position": row.position, "logs_payments": row.track != "day_job",
            "this_month_cents": sum(item.amount_cents for item in mine if item.received_on >= month),
            "year_cents": sum(item.amount_cents for item in mine if item.received_on >= financial_year_start(today)),
            "last_received_on": max((item.received_on for item in mine), default=None)}


def invoice_json(row: Invoice, today: date, names: dict[int, str], titles: dict[int, str], holders: set[int], percent: float | None) -> dict:
    late = (today - row.due_on).days if row.status == "sent" and row.due_on and row.due_on < today else 0
    return {"id": row.id, "title": row.title, "amount_cents": row.amount_cents, "status": row.status, "state": invoice_state(row, today),
            "stream_id": row.stream_id, "stream": names.get(row.stream_id) if row.stream_id else None,
            "project_id": None if row.project_id in holders else row.project_id,
            "project": None if row.project_id in holders else titles.get(row.project_id),
            "issued_on": row.issued_on, "due_on": row.due_on, "overdue_days": late, "chased_on": row.chased_on, "note": row.note,
            "paid_on": None, "set_aside_cents": set_aside(row.amount_cents, percent), "kind": row.kind}


def payment_json(row: ReceivedIncome, names: dict[int, str], titles: dict[int, str], holders: set[int], percent: float | None,
                 from_invoice: set[int]) -> dict:
    counts = row.track != "day_job"
    return {"id": row.id, "amount_cents": row.amount_cents, "received_on": row.received_on, "kind": row.receipt_type,
            "kind_label": RECEIPT_KINDS.get(row.receipt_type, "Other"), "note": row.note,
            "stream_id": row.stream_id, "stream": names.get(row.stream_id) if row.stream_id else None,
            "project_id": None if row.project_id in holders else row.project_id,
            "project": None if row.project_id in holders else titles.get(row.project_id),
            "set_aside_cents": set_aside(row.amount_cents, percent) if counts else None, "from_invoice": row.id in from_invoice}


def screen(session: Session) -> dict:
    """Everything the Vault shows, in one request."""
    from . import paid_work
    today = crew_life.local_today(session)
    every = streams(session, include_removed=True)
    names = {row.id: row.name for row in every}
    projects = list(session.exec(select(Project)).all())
    titles = {row.id: row.title for row in projects}
    holders = {row.id for row in projects if HOLDER_TAG in (row.tags or "").split(",")}
    percent = tax_percent(session)
    fy_start = financial_year_start(today)
    receipts = list(session.exec(select(ReceivedIncome).where(ReceivedIncome.received_on >= min(fy_start, today - timedelta(days=400)))
                                 .order_by(ReceivedIncome.received_on.desc(), ReceivedIncome.id.desc())).all())
    outside = _outside(receipts)
    invoices = list(session.exec(select(Invoice).where(Invoice.status != "cancelled")).all())
    paid_dates = {row.id: row.received_on for row in receipts}
    from_invoice = {row.paid_income_id for row in invoices if row.paid_income_id}
    open_rows = [row for row in invoices if row.status in ("draft", "sent")]
    open_rows.sort(key=lambda row: ({"overdue": 0, "due_soon": 1, "sent": 2, "draft": 3}[invoice_state(row, today)], row.due_on or date.max, row.id))
    paid_rows = [row for row in invoices if row.status == "paid" and row.paid_income_id in paid_dates
                 and paid_dates[row.paid_income_id] >= today - timedelta(days=PAID_LATELY_DAYS)]
    paid_rows.sort(key=lambda row: paid_dates[row.paid_income_id], reverse=True)

    def with_paid(row: Invoice) -> dict:
        item = invoice_json(row, today, names, titles, holders, percent)
        item["paid_on"] = paid_dates.get(row.paid_income_id)
        return item

    history = path.history(session, today)
    recent = history[-4:-1]
    active = [row for row in every if row.status == "active"]
    outside_streams = [row for row in active if row.track != "day_job"]
    day_job = next((row for row in active if row.track == "day_job"), None)
    member = quartermaster(session)
    fy_outside = sum(row.amount_cents for row in outside if row.received_on >= fy_start)
    return {
        "today": today.isoformat(),
        "officer": {"id": member.id, "name": member.name, "role": member.role, "seat": member.seat, "color": member.color} if member else None,
        "summary": {
            "this_month_cents": history[-1]["total_cents"],
            "average_cents": round(sum(row["total_cents"] for row in recent) / len(recent)),
            "expected_monthly_cents": sum(row.expected_monthly_cents or 0 for row in outside_streams),
            "not_set": sum(row.expected_monthly_cents is None for row in outside_streams),
            "day_job_monthly_cents": day_job.expected_monthly_cents if day_job else None,
            "owed_cents": sum(row.amount_cents for row in open_rows if row.status == "sent"),
            "overdue_cents": sum(row.amount_cents for row in open_rows if invoice_state(row, today) == "overdue"),
        },
        "streams": [stream_json(row, receipts, today) for row in every if row.status != "removed"],
        "removed": [{"id": row.id, "name": row.name} for row in every if row.status == "removed"],
        "invoices": [with_paid(row) for row in open_rows],
        "paid_invoices": [with_paid(row) for row in paid_rows[:10]],
        "payments": [payment_json(row, names, titles, holders, percent, from_invoice) for row in outside[:RECENT_PAYMENTS]],
        "tax": {"percent": percent, "since": fy_start.isoformat(), "received_cents": fy_outside, "set_aside_cents": set_aside(fy_outside, percent)},
        "projects": [{"id": row.id, "title": row.title} for row in projects
                     if row.id not in holders and row.status not in quests.FINISHED and not row.is_day_job],
        "kinds": KINDS, "receipt_kinds": RECEIPT_KINDS,
        "work": paid_work.work(session, today),
        "commissions": [paid_work.commission_json(session, row, today, names, titles, holders, percent) for row in paid_work.commissions(session)],
        "freedom": paid_work.freedom(session, today),
    }


def glance(session: Session, today: date) -> dict:
    """The carousel's line for the Vault."""
    history = path.history(session, today)
    month = history[-1]["total_cents"]
    recent = history[-4:-1]
    average = round(sum(row["total_cents"] for row in recent) / len(recent))
    overdue = [row for row in session.exec(select(Invoice).where(Invoice.status == "sent")).all() if row.due_on and row.due_on < today]
    expected = [row for row in streams(session) if row.status == "active" and row.track != "day_job"]
    planned = sum(row.expected_monthly_cents or 0 for row in expected)

    def light(label: str, value: str, symbol: str, cents: int | None = None) -> dict:
        return {"label": label, "value": value, "symbol": symbol, "progress": None, "cents": cents}

    highlights = [light("This month", money(month), "arrow.down.circle", month),
                  light("Monthly average", money(average), "chart.line.uptrend.xyaxis", average)]
    if overdue:
        highlights.append(light("Overdue", f"{len(overdue)} invoice{'s' if len(overdue) != 1 else ''}", "exclamationmark.triangle.fill"))
    elif planned:
        highlights.append(light("Expected", f"{money(planned)} a month", "calendar", planned))
    return {"line": f"{money(month)} in this month",
            "detail": f"{len(overdue)} invoice{'s' if len(overdue) != 1 else ''} overdue" if overdue else "",
            "badge": len(overdue), "highlights": highlights[:3]}
