"""Paid hours, commissions and freedom milestones (Phase 2, slice G). Plain rules, no AI (core principle 1).

- Any project or mission can be paid: hourly (with a rate), a fixed fee, or a commission (a fee paid in milestones),
  linked to an income stream. A mission with no pay of its own is paid as its project is.
- Time is logged by a one-tap timer or added afterwards. The phone starts and stops the timer with its own clock,
  so it works offline. Logged time also counts towards the mission's sessions (logged_minutes).
- Unbilled hours on hourly work turn into an invoice draft when Marcus asks (or taps the Bridge suggestion). He checks
  it and sends it himself. Cancelling that draft frees the hours again.
- A commission's deposit and milestones are each an invoice (kind "milestone"), drafts until Marcus sends them. A draft
  milestone coming due offers "Send invoice" on the Bridge.
- Freedom milestones: income outside the day job, averaged over the last three full months, against the replacement
  target from the financial profile, at 25, 50, 75 and 100%. The first time each is reached is kept, so the phone
  celebrates it once. The runway is savings Marcus enters divided by monthly expenses.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlmodel import Session, select

from . import crew_life, notifications, path, vault
from .models import FinancialProfile, IncomeStream, Invoice, Project, ProjectTask, WorkLog

PAID_KINDS = {"hourly": "Hourly", "fixed": "Fixed fee", "commission": "Commission"}
MISSION_KINDS = ("hourly", "fixed")
MILESTONES = (25, 50, 75, 100)
LONGEST_RUN_MINUTES = 16 * 60  # a timer left running overnight is capped, not billed for days
BILL_AFTER_DAYS = 14  # unbilled hours this old offer "make an invoice draft" on the Bridge
SEND_MILESTONE_DAYS = 3  # a draft milestone due within this many days offers "send it" on the Bridge
RECENT_LOGS = 12


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(moment: datetime) -> datetime:
    return moment.replace(tzinfo=timezone.utc) if moment.tzinfo is None else moment.astimezone(timezone.utc)


def _zone(session: Session) -> ZoneInfo:
    try:
        return ZoneInfo(notifications.settings_for(session).timezone)
    except Exception:
        return ZoneInfo("Australia/Melbourne")


def _local_day(session: Session, moment: datetime) -> date:
    return _aware(moment).astimezone(_zone(session)).date()


def hours_text(minutes: int) -> str:
    hours, rest = divmod(minutes, 60)
    if not hours:
        return f"{rest} min"
    return f"{hours}h" + (f" {rest:02d}m" if rest else "")


def amount(minutes: int, rate_cents: int | None) -> int:
    return round(minutes * (rate_cents or 0) / 60)


# ---------------------------------------------------------------- how work is paid

def pay(project: Project | None, task: ProjectTask | None = None) -> dict:
    """The pay that applies: the mission's own, else its project's."""
    source = task if task is not None and task.paid_kind else project
    if source is None or not source.paid_kind:
        return {"kind": "", "rate_cents": None, "fee_cents": None, "stream_id": project.stream_id if project else None, "own": False}
    return {"kind": source.paid_kind, "rate_cents": source.rate_cents, "fee_cents": source.fee_cents,
            "stream_id": source.stream_id or (project.stream_id if project else None), "own": source is task}


def set_pay(session: Session, target: Project | ProjectTask, changes: dict) -> None:
    """Set how a project or mission is paid. A kind of "" turns it off (a mission then follows its project)."""
    kind = changes.get("paid_kind", target.paid_kind)
    allowed = MISSION_KINDS if isinstance(target, ProjectTask) else tuple(PAID_KINDS)
    if kind and kind not in allowed:
        raise ValueError("A mission is paid by the hour or a fixed fee." if isinstance(target, ProjectTask)
                         else "Choose hourly, fixed fee or commission.")
    for key in ("rate_cents", "fee_cents"):
        if changes.get(key) is not None and changes[key] < 0:
            raise ValueError("Amounts can't be negative.")
    if changes.get("stream_id") is not None:
        stream = session.get(IncomeStream, changes["stream_id"])
        if stream is None:
            raise LookupError("That income stream isn't on the ship.")
        if stream.track == "day_job":
            raise ValueError("Day Job pay isn't tracked by the hour here. Choose a stream outside the day job.")
    target.paid_kind = kind or ""
    for key in ("rate_cents", "fee_cents", "stream_id"):
        if key in changes:
            setattr(target, key, changes[key])
    if not target.paid_kind:
        target.rate_cents = target.fee_cents = None
    target.updated_at = _now()
    session.add(target)
    session.commit()


# ---------------------------------------------------------------- the timer and added hours

def running(session: Session) -> WorkLog | None:
    return session.exec(select(WorkLog).where(WorkLog.started_at.is_not(None), WorkLog.ended_at.is_(None))
                        .order_by(WorkLog.id.desc())).first()


def _check_target(session: Session, project_id: int, task_id: int | None) -> tuple[Project, ProjectTask | None]:
    project = session.get(Project, project_id)
    if project is None:
        raise LookupError("That project isn't on the ship.")
    task = session.get(ProjectTask, task_id) if task_id else None
    if task_id and (task is None or task.project_id != project.id):
        raise LookupError("That mission isn't on the ship.")
    return project, task


def _count_on_mission(session: Session, log: WorkLog, minutes: int) -> None:
    task = session.get(ProjectTask, log.task_id) if log.task_id else None
    if task is not None:
        task.logged_minutes = max(0, (task.logged_minutes or 0) + minutes)
        if minutes > 0:
            task.last_session_on = max(task.last_session_on or log.worked_on, log.worked_on)
        session.add(task)


def _rate(project: Project, task: ProjectTask | None) -> int | None:
    terms = pay(project, task)
    return terms["rate_cents"] if terms["kind"] == "hourly" else None


def start(session: Session, project_id: int, task_id: int | None = None, started_at: datetime | None = None,
          client_id: str = "") -> WorkLog:
    """Start the timer. One runs at a time: starting another stops the first at the same moment."""
    if client_id:
        existing = session.exec(select(WorkLog).where(WorkLog.client_id == client_id)).first()
        if existing:
            return existing
    project, task = _check_target(session, project_id, task_id)
    started = _aware(started_at or _now())
    current = running(session)
    if current is not None:
        stop(session, current, max(started, _aware(current.started_at)))
    log = WorkLog(project_id=project.id, task_id=task.id if task else None, started_at=started, worked_on=_local_day(session, started),
                  client_id=client_id, room=vault.ROOM, track=project.track or "creative")
    session.add(log)
    session.commit()
    session.refresh(log)
    return log


def stop(session: Session, log: WorkLog, ended_at: datetime | None = None) -> WorkLog:
    """Stop a running timer. Stopping one already stopped changes nothing."""
    if log.ended_at is not None or log.started_at is None:
        return log
    ended = _aware(ended_at or _now())
    started = _aware(log.started_at)
    if ended < started:
        ended = started
    minutes = min(LONGEST_RUN_MINUTES, max(1, round((ended - started).total_seconds() / 60)))
    project, task = _check_target(session, log.project_id, log.task_id)
    log.ended_at, log.minutes, log.rate_cents, log.updated_at = ended, minutes, _rate(project, task), _now()
    session.add(log)
    _count_on_mission(session, log, minutes)
    session.commit()
    session.refresh(log)
    return log


def add_hours(session: Session, project_id: int, minutes: int, worked_on: date, task_id: int | None = None, note: str = "",
              client_id: str = "") -> WorkLog:
    """Hours added afterwards."""
    if client_id:
        existing = session.exec(select(WorkLog).where(WorkLog.client_id == client_id)).first()
        if existing:
            return existing
    if not 0 < minutes <= 24 * 60:
        raise ValueError("Enter between a minute and 24 hours.")
    project, task = _check_target(session, project_id, task_id)
    log = WorkLog(project_id=project.id, task_id=task.id if task else None, minutes=minutes, worked_on=worked_on,
                  rate_cents=_rate(project, task), note=note.strip()[:300], client_id=client_id, room=vault.ROOM,
                  track=project.track or "creative")
    session.add(log)
    _count_on_mission(session, log, minutes)
    session.commit()
    session.refresh(log)
    return log


def edit_log(session: Session, log: WorkLog, changes: dict) -> WorkLog:
    if log.invoice_id is not None:
        raise ValueError("These hours are on an invoice. Cancel that invoice draft to change them.")
    if changes.get("minutes") is not None:
        if log.ended_at is None and log.started_at is not None:
            raise ValueError("Stop the timer first.")
        if not 0 < changes["minutes"] <= 24 * 60:
            raise ValueError("Enter between a minute and 24 hours.")
        _count_on_mission(session, log, changes["minutes"] - log.minutes)
        log.minutes = changes["minutes"]
    if changes.get("worked_on") is not None:
        log.worked_on = changes["worked_on"]
    if changes.get("note") is not None:
        log.note = changes["note"].strip()[:300]
    log.updated_at = _now()
    session.add(log)
    session.commit()
    session.refresh(log)
    return log


def remove_log(session: Session, log: WorkLog) -> None:
    if log.invoice_id is not None:
        raise ValueError("These hours are on an invoice. Cancel that invoice draft first.")
    _count_on_mission(session, log, -log.minutes)
    session.delete(log)
    session.commit()


# ---------------------------------------------------------------- billing hours

def _unbilled_logs(session: Session, project_id: int | None = None) -> list[WorkLog]:
    query = select(WorkLog).where(WorkLog.invoice_id.is_(None), WorkLog.minutes > 0, WorkLog.rate_cents.is_not(None))
    if project_id is not None:
        query = query.where(WorkLog.project_id == project_id)
    return list(session.exec(query.order_by(WorkLog.worked_on, WorkLog.id)).all())


def unbilled(session: Session) -> list[dict]:
    """Hourly time not yet on an invoice, one row per project."""
    groups: dict[int, list[WorkLog]] = {}
    for log in _unbilled_logs(session):
        groups.setdefault(log.project_id, []).append(log)
    rows = []
    for project_id, logs in groups.items():
        project = session.get(Project, project_id)
        if project is None:
            continue
        minutes = sum(log.minutes for log in logs)
        rows.append({"project_id": project_id, "project": project.title, "minutes": minutes, "hours": hours_text(minutes),
                     "amount_cents": sum(amount(log.minutes, log.rate_cents) for log in logs), "since": logs[0].worked_on,
                     "stream_id": pay(project)["stream_id"], "logs": len(logs)})
    rows.sort(key=lambda row: row["since"])
    return rows


def draft_from_hours(session: Session, project_id: int) -> Invoice:
    """Turn a project's unbilled hours into one invoice draft, for Marcus to check and send himself."""
    project = session.get(Project, project_id)
    if project is None:
        raise LookupError("That project isn't on the ship.")
    logs = _unbilled_logs(session, project_id)
    if not logs:
        raise ValueError("There are no unbilled hours on this project.")
    stream_id = pay(project)["stream_id"]
    if not stream_id:
        raise ValueError("Choose which income stream this project pays into first (How it's paid).")
    minutes = sum(log.minutes for log in logs)
    total = sum(amount(log.minutes, log.rate_cents) for log in logs)
    first, last = logs[0].worked_on, logs[-1].worked_on
    span = f"{first:%-d %b}" if first == last else f"{first:%-d %b} to {last:%-d %b}"
    invoice = vault.add_invoice(session, stream_id, f"{project.title}: {hours_text(minutes)}", total, project_id=project.id,
                                status="draft", note=f"Hours worked {span}.")
    invoice.kind = "hours"
    session.add(invoice)
    for log in logs:
        log.invoice_id, log.updated_at = invoice.id, _now()
        session.add(log)
    session.commit()
    session.refresh(invoice)
    return invoice


def release(session: Session, invoice: Invoice) -> None:
    """A cancelled hours draft frees its hours to be billed again."""
    for log in session.exec(select(WorkLog).where(WorkLog.invoice_id == invoice.id)).all():
        log.invoice_id, log.updated_at = None, _now()
        session.add(log)


# ---------------------------------------------------------------- commissions

def add_milestone(session: Session, project_id: int, title: str, amount_cents: int, due_on: date | None = None,
                  client_id: str = "") -> Invoice:
    """A commission's deposit or payment step: an invoice draft against the commission's stream."""
    if client_id:
        existing = session.exec(select(Invoice).where(Invoice.client_id == client_id)).first()
        if existing:
            return existing
    project = session.get(Project, project_id)
    if project is None:
        raise LookupError("That project isn't on the ship.")
    if project.paid_kind not in ("commission", "fixed"):
        raise ValueError("Set this project as a commission or fixed fee first.")
    if not project.stream_id:
        raise ValueError("Choose which income stream this project pays into first.")
    invoice = vault.add_invoice(session, project.stream_id, title, amount_cents, due_on=due_on, project_id=project.id,
                                status="draft", client_id=client_id)
    invoice.kind = "milestone"
    session.add(invoice)
    session.commit()
    session.refresh(invoice)
    return invoice


def commission_json(session: Session, project: Project, today: date, names: dict[int, str], titles: dict[int, str],
                    holders: set[int], percent: float | None) -> dict:
    steps = list(session.exec(select(Invoice).where(Invoice.project_id == project.id, Invoice.kind == "milestone",
                                                    Invoice.status != "cancelled")
                              .order_by(Invoice.due_on.is_(None), Invoice.due_on, Invoice.id)).all())
    fee = project.fee_cents or 0
    planned = sum(row.amount_cents for row in steps)
    return {"project_id": project.id, "title": project.title, "kind": project.paid_kind, "fee_cents": project.fee_cents,
            "stream_id": project.stream_id, "stream": names.get(project.stream_id) if project.stream_id else None,
            "paid_cents": sum(row.amount_cents for row in steps if row.status == "paid"),
            "planned_cents": planned, "unplanned_cents": max(0, fee - planned) if fee else None,
            "milestones": [vault.invoice_json(row, today, names, titles, holders, percent) for row in steps]}


def commissions(session: Session) -> list[Project]:
    return list(session.exec(select(Project).where(Project.paid_kind.in_(["commission", "fixed"]),
                                                   Project.status.not_in(["done", "archived"])).order_by(Project.id)).all())


# ---------------------------------------------------------------- Bridge suggestions

def bridge_candidates(session: Session, today: date) -> list[dict]:
    found = []
    for row in unbilled(session):
        age = (today - row["since"]).days
        if age >= BILL_AFTER_DAYS and row["stream_id"]:
            found.append({"key": f"bill-{row['project_id']}-{row['since'].isoformat()}", "kind": "bill", "track": "creative",
                          "base": 50.0 + min(10.0, age / 7), "title": f"Bill {row['project']}",
                          "detail": f"{row['hours']} unbilled · {vault.money(row['amount_cents'])} · since {row['since']:%-d %b}",
                          "room": vault.ROOM, "quest_id": row["project_id"], "bonus": 0.0})
    drafts = session.exec(select(Invoice).where(Invoice.kind == "milestone", Invoice.status == "draft",
                                                Invoice.due_on.is_not(None))).all()
    for row in sorted(drafts, key=lambda item: item.due_on):
        days = (row.due_on - today).days
        if days <= SEND_MILESTONE_DAYS:
            project = session.get(Project, row.project_id)
            when = "due today" if days == 0 else f"due in {days} day{'s' if days != 1 else ''}" if days > 0 else f"{-days} day{'s' if days != -1 else ''} late"
            found.append({"key": f"send-invoice-{row.id}-{row.due_on.isoformat()}", "kind": "send_invoice", "track": "creative",
                          "base": 55.0 + (5.0 if days <= 0 else 0.0), "title": f"Send invoice: {row.title}",
                          "detail": f"{vault.money(row.amount_cents)} · {when}" + (f" · {project.title}" if project else ""),
                          "room": vault.ROOM, "invoice_id": row.id, "bonus": 0.0})
    return found[:3]


# ---------------------------------------------------------------- freedom milestones and the runway

def _hits(profile: FinancialProfile | None) -> dict[str, str]:
    try:
        value = json.loads(profile.freedom_hits) if profile and profile.freedom_hits else {}
        return value if isinstance(value, dict) else {}
    except (TypeError, json.JSONDecodeError):
        return {}


def freedom(session: Session, today: date | None = None) -> dict:
    """Outside income against the replacement target. Records the first time each milestone is reached."""
    today = today or crew_life.local_today(session)
    profile = session.get(FinancialProfile, 1)
    target = round(profile.replacement_income_target * 100) if profile and profile.replacement_income_target else None
    history = path.history(session, today)
    recent = history[-4:-1]
    current = round(sum(row["total_cents"] for row in recent) / len(recent))
    percent = min(100, current * 100 // target) if target else None
    hits = _hits(profile)
    if target and profile is not None:
        new = {str(mark): today.isoformat() for mark in MILESTONES if percent >= mark and str(mark) not in hits}
        if new:
            hits.update(new)
            profile.freedom_hits = json.dumps(hits, sort_keys=True)
            session.add(profile)
            session.commit()
    expenses = round(profile.monthly_expenses * 100) if profile and profile.monthly_expenses else None
    savings = profile.savings_cents if profile else None
    runway = round(savings / expenses, 1) if savings is not None and expenses else None
    nxt = next((mark for mark in MILESTONES if percent is None or percent < mark), None)
    return {
        "target_cents": target, "current_cents": current, "percent": percent,
        "months": [{"month": row["month"], "cents": row["total_cents"]} for row in recent],
        "milestones": [{"percent": mark, "cents": round(target * mark / 100) if target else None,
                        "reached": bool(percent is not None and percent >= mark), "first_reached_on": hits.get(str(mark))}
                       for mark in MILESTONES],
        "next": {"percent": nxt, "to_go_cents": max(0, round(target * nxt / 100) - current)} if target and nxt else None,
        "savings_cents": savings, "monthly_expenses_cents": expenses, "runway_months": runway,
    }


def set_freedom(session: Session, changes: dict) -> None:
    """Savings, the replacement target and monthly expenses. Null clears one. Target and expenses are the profile's own."""
    for key in ("savings_cents", "target_cents", "monthly_expenses_cents"):
        if changes.get(key) is not None and changes[key] < 0:
            raise ValueError("Amounts can't be negative.")
    profile = session.get(FinancialProfile, 1) or FinancialProfile(id=1)
    if "savings_cents" in changes:
        profile.savings_cents = changes["savings_cents"]
    if "target_cents" in changes:
        profile.replacement_income_target = changes["target_cents"] / 100 if changes["target_cents"] is not None else None
    if "monthly_expenses_cents" in changes:
        profile.monthly_expenses = changes["monthly_expenses_cents"] / 100 if changes["monthly_expenses_cents"] is not None else None
    profile.updated_at = _now()
    session.add(profile)
    session.commit()


# ---------------------------------------------------------------- what the screens show

def log_json(log: WorkLog, titles: dict[int, str], missions: dict[int, str]) -> dict:
    return {"id": log.id, "project_id": log.project_id, "project": titles.get(log.project_id, ""), "task_id": log.task_id,
            "mission": missions.get(log.task_id) if log.task_id else None, "minutes": log.minutes, "worked_on": log.worked_on,
            "started_at": _aware(log.started_at).isoformat() if log.started_at else None,
            "running": log.started_at is not None and log.ended_at is None, "rate_cents": log.rate_cents,
            "amount_cents": amount(log.minutes, log.rate_cents) if log.rate_cents else None,
            "billed": log.invoice_id is not None, "note": log.note, "client_id": log.client_id}


def work(session: Session, today: date) -> dict:
    """The Vault's paid-work card: the running timer, hours this week, what's unbilled, and recent time."""
    titles = {row.id: row.title for row in session.exec(select(Project)).all()}
    recent = list(session.exec(select(WorkLog).order_by(WorkLog.worked_on.desc(), WorkLog.id.desc()).limit(RECENT_LOGS)).all())
    ids = {log.task_id for log in recent if log.task_id}
    current = running(session)
    if current is not None and current.task_id:
        ids.add(current.task_id)
    missions = {row.id: row.title for row in session.exec(select(ProjectTask).where(ProjectTask.id.in_(ids))).all()} if ids else {}
    week_start = today - timedelta(days=today.weekday())
    week = session.exec(select(WorkLog).where(WorkLog.worked_on >= week_start)).all()
    paid = [row for row in session.exec(select(Project).where(Project.paid_kind != "", Project.status.not_in(["done", "archived"]))).all()]
    return {
        "running": log_json(current, titles, missions) if current else None,
        "week_minutes": sum(log.minutes for log in week),
        "unbilled": unbilled(session),
        "recent": [log_json(log, titles, missions) for log in recent if not (log.started_at and log.ended_at is None)],
        "paid_projects": [{"id": row.id, "title": row.title, "kind": row.paid_kind, "rate_cents": row.rate_cents} for row in paid],
    }


def project_pay(session: Session, project: Project, tasks: list[ProjectTask]) -> dict:
    """What the project screen shows about pay: its terms, its time and, for a commission, its milestones."""
    names = {row.id: row.name for row in vault.streams(session, include_removed=True)}
    logs = list(session.exec(select(WorkLog).where(WorkLog.project_id == project.id)).all())
    unbilled_logs = [log for log in logs if log.invoice_id is None and log.rate_cents is not None and log.minutes]
    today = crew_life.local_today(session)
    result = {
        "kind": project.paid_kind, "rate_cents": project.rate_cents, "fee_cents": project.fee_cents, "stream_id": project.stream_id,
        "stream": names.get(project.stream_id) if project.stream_id else None,
        "logged_minutes": sum(log.minutes for log in logs),
        "unbilled_minutes": sum(log.minutes for log in unbilled_logs),
        "unbilled_cents": sum(amount(log.minutes, log.rate_cents) for log in unbilled_logs),
        "streams": [{"id": row.id, "name": row.name} for row in vault.streams(session) if row.track != "day_job"],
        "missions": {str(task.id): pay(project, task) for task in tasks},
        "commission": None,
    }
    if project.paid_kind in ("commission", "fixed"):
        titles = {project.id: project.title}
        result["commission"] = commission_json(session, project, today, names, titles, set(), vault.tax_percent(session))
    return result
