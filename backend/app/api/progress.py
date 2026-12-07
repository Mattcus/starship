"""Goals, commitments, invoices, money summary and week planning."""
import asyncio
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from .. import calendar_service, crew_life, planning
from ..models import (Commitment, FinancialProfile, Goal, Invoice, Meeting, Project, ProjectTask, ProposedBlock,
                      ReceivedIncome)
from .common import _ensure_block_available, log, require_auth, session_dep

router = APIRouter(dependencies=[Depends(require_auth)])
GOAL_AREAS = {"career", "creative", "financial", "wellbeing", "life"}
GOAL_TRACKING = {"manual", "monthly_income", "projects_shipped", "workouts_week"}


class GoalRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    area: str | None = None
    why: str | None = None
    target_date: date | None = None
    metric_label: str | None = None
    target_value: float | None = None
    current_value: float | None = None
    tracks: str | None = None
    status: str | None = None


class CommitmentRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=240)
    for_date: date | None = None
    status: str | None = None
    project_id: int | None = None
    task_id: int | None = None
    note: str | None = None


class InvoiceRequest(BaseModel):
    project_id: int | None = None
    title: str | None = Field(default=None, min_length=1, max_length=200)
    amount: float | None = Field(default=None, gt=0, le=100000000)
    issued_on: date | None = None
    due_on: date | None = None
    status: str | None = None
    note: str | None = None


class InvoicePaidRequest(BaseModel):
    received_on: date


class ActionItemTaskRequest(BaseModel):
    project_id: int


class PlanApprovalRequest(BaseModel):
    block_ids: list[int] | None = None


def _month_key(day: date) -> str:
    return f"{day.year:04d}-{day.month:02d}"


def _monthly_received(session: Session, months: int, today: date) -> list[dict]:
    first = date(today.year, today.month, 1)
    starts = []
    for _ in range(months):
        starts.append(first)
        first = (first - timedelta(days=1)).replace(day=1)
    starts.reverse()
    totals = {_month_key(start): 0 for start in starts}
    for row in session.exec(select(ReceivedIncome).where(ReceivedIncome.received_on >= starts[0])).all():
        key = _month_key(row.received_on)
        if key in totals:
            totals[key] += row.amount_cents
    from ..models import PastIncome
    for row in session.exec(select(PastIncome)).all():
        if row.month in totals:
            totals[row.month] += row.amount_cents
    return [{"month": key, "received_cents": value} for key, value in totals.items()]


def three_month_average_cents(session: Session, today: date) -> int:
    """Average of the last three complete months of received income."""
    months = _monthly_received(session, 4, today)[:-1]
    return round(sum(month["received_cents"] for month in months) / 3)


def goal_json(session: Session, goal: Goal, projects: list[Project], today: date) -> dict:
    linked = [p for p in projects if p.goal_id == goal.id]
    current, target = goal.current_value, goal.target_value
    if goal.tracks == "monthly_income":
        current = three_month_average_cents(session, today) / 100
    elif goal.tracks == "projects_shipped":
        current = float(sum(1 for p in linked if p.status == "done"))
    elif goal.tracks == "workouts_week":  # the Gym's Health goal: workouts done this week (Phase 4, slice G)
        from ..build import week_done
        current = float(week_done(session, today))
    if target:
        percent = max(0, min(100, round((current or 0) * 100 / target)))
    elif linked:
        percent = round(sum(p.progress for p in linked) / len(linked))
    else:
        percent = None
    return {**goal.model_dump(mode="json"), "current_value": current, "progress_percent": percent,
            "projects": [{"id": p.id, "title": p.title, "status": p.status, "progress": p.progress} for p in linked]}


@router.get("/api/goals")
def list_goals(session: Session = Depends(session_dep)):
    today = crew_life.local_today(session)
    projects = list(session.exec(select(Project)).all())
    goals = session.exec(select(Goal).order_by(Goal.status, Goal.target_date.is_(None), Goal.target_date, Goal.id)).all()
    return [goal_json(session, goal, projects, today) for goal in goals]


def _apply_goal(goal: Goal, body: GoalRequest) -> Goal:
    data = body.model_dump(exclude_unset=True)
    if "area" in data and data["area"] not in GOAL_AREAS:
        raise HTTPException(422, "Area must be career, creative, financial, wellbeing or life.")
    if "tracks" in data and data["tracks"] not in GOAL_TRACKING:
        raise HTTPException(422, "Tracking must be manual, monthly_income, projects_shipped or workouts_week.")
    if "status" in data and data["status"] not in {"active", "achieved", "paused", "dropped"}:
        raise HTTPException(422, "Unsupported goal status.")
    for key, value in data.items():
        setattr(goal, key, value)
    goal.updated_at = datetime.now(timezone.utc)
    return goal


@router.post("/api/goals", status_code=201)
def create_goal(body: GoalRequest, session: Session = Depends(session_dep)):
    if not body.title:
        raise HTTPException(422, "A goal needs a title.")
    goal = _apply_goal(Goal(title=body.title), body)
    session.add(goal)
    session.commit()
    session.refresh(goal)
    return goal_json(session, goal, list(session.exec(select(Project)).all()), crew_life.local_today(session))


@router.patch("/api/goals/{goal_id}")
def update_goal(goal_id: int, body: GoalRequest, session: Session = Depends(session_dep)):
    goal = session.get(Goal, goal_id)
    if goal is None:
        raise HTTPException(404, "Goal not found")
    session.add(_apply_goal(goal, body))
    session.commit()
    session.refresh(goal)
    return goal_json(session, goal, list(session.exec(select(Project)).all()), crew_life.local_today(session))


@router.delete("/api/goals/{goal_id}", status_code=204)
def delete_goal(goal_id: int, session: Session = Depends(session_dep)):
    goal = session.get(Goal, goal_id)
    if goal is None:
        raise HTTPException(404, "Goal not found")
    for project in session.exec(select(Project).where(Project.goal_id == goal_id)).all():
        project.goal_id = None
        session.add(project)
    session.delete(goal)
    session.commit()


@router.get("/api/commitments")
def list_commitments(start: date | None = None, end: date | None = None, session: Session = Depends(session_dep)):
    today = crew_life.local_today(session)
    start, end = start or today - timedelta(days=7), end or today + timedelta(days=7)
    return list(session.exec(select(Commitment).where(Commitment.for_date >= start, Commitment.for_date <= end)
                             .order_by(Commitment.for_date, Commitment.id)).all())


@router.post("/api/commitments", status_code=201, response_model=Commitment)
def create_commitment(body: CommitmentRequest, session: Session = Depends(session_dep)):
    if not body.title:
        raise HTTPException(422, "What are you committing to?")
    commitment = Commitment(title=body.title.strip(), for_date=body.for_date or crew_life.local_today(session),
                            project_id=body.project_id, task_id=body.task_id, note=body.note or "")
    session.add(commitment)
    session.commit()
    session.refresh(commitment)
    return commitment


@router.patch("/api/commitments/{commitment_id}", response_model=Commitment)
def update_commitment(commitment_id: int, body: CommitmentRequest, session: Session = Depends(session_dep)):
    commitment = session.get(Commitment, commitment_id)
    if commitment is None:
        raise HTTPException(404, "Commitment not found")
    data = body.model_dump(exclude_unset=True)
    if "status" in data and data["status"] not in {"open", "done", "missed", "dropped"}:
        raise HTTPException(422, "Status must be open, done, missed or dropped.")
    for key, value in data.items():
        setattr(commitment, key, value)
    commitment.updated_at = datetime.now(timezone.utc)
    # Finishing a commitment tied to a task finishes the task too.
    if data.get("status") == "done" and commitment.task_id:
        from .. import tools
        tools.update_project_task(session, commitment.task_id, {"status": "done"})
    session.add(commitment)
    session.commit()
    session.refresh(commitment)
    return commitment


@router.delete("/api/commitments/{commitment_id}", status_code=204)
def delete_commitment(commitment_id: int, session: Session = Depends(session_dep)):
    commitment = session.get(Commitment, commitment_id)
    if commitment is None:
        raise HTTPException(404, "Commitment not found")
    session.delete(commitment)
    session.commit()


def _invoice_json(session: Session, invoice: Invoice, today: date) -> dict:
    project = session.get(Project, invoice.project_id)
    overdue_days = (today - invoice.due_on).days if invoice.status == "sent" and invoice.due_on and invoice.due_on < today else 0
    return {**invoice.model_dump(mode="json"), "project_title": project.title if project else "Deleted project",
            "overdue_days": overdue_days}


@router.get("/api/invoices")
def list_invoices(session: Session = Depends(session_dep)):
    today = crew_life.local_today(session)
    rows = session.exec(select(Invoice).order_by(Invoice.status, Invoice.due_on.is_(None), Invoice.due_on, Invoice.id.desc())).all()
    return [_invoice_json(session, row, today) for row in rows]


@router.post("/api/invoices", status_code=201)
def create_invoice(body: InvoiceRequest, session: Session = Depends(session_dep)):
    if body.project_id is None or session.get(Project, body.project_id) is None:
        raise HTTPException(422, "Choose the project this invoice belongs to.")
    if not body.amount or not body.title:
        raise HTTPException(422, "An invoice needs a title and amount.")
    invoice = Invoice(project_id=body.project_id, title=body.title.strip(), amount_cents=round(body.amount * 100),
                      issued_on=body.issued_on, due_on=body.due_on, status=body.status or "sent", note=body.note or "")
    session.add(invoice)
    session.commit()
    session.refresh(invoice)
    return _invoice_json(session, invoice, crew_life.local_today(session))


@router.patch("/api/invoices/{invoice_id}")
def update_invoice(invoice_id: int, body: InvoiceRequest, session: Session = Depends(session_dep)):
    invoice = session.get(Invoice, invoice_id)
    if invoice is None:
        raise HTTPException(404, "Invoice not found")
    data = body.model_dump(exclude_unset=True)
    if "status" in data and data["status"] not in {"draft", "sent", "cancelled"}:
        raise HTTPException(422, "Use 'Mark paid' to record payment; status can be draft, sent or cancelled.")
    if "amount" in data:
        invoice.amount_cents = round(data.pop("amount") * 100)
    for key, value in data.items():
        setattr(invoice, key, value)
    invoice.updated_at = datetime.now(timezone.utc)
    session.add(invoice)
    session.commit()
    session.refresh(invoice)
    return _invoice_json(session, invoice, crew_life.local_today(session))


@router.post("/api/invoices/{invoice_id}/paid")
def mark_invoice_paid(invoice_id: int, body: InvoicePaidRequest, session: Session = Depends(session_dep)):
    """Record the payment as received income and close the invoice."""
    invoice = session.get(Invoice, invoice_id)
    if invoice is None:
        raise HTTPException(404, "Invoice not found")
    if invoice.status == "paid":
        raise HTTPException(409, "This invoice is already marked paid.")
    income = ReceivedIncome(project_id=invoice.project_id, amount_cents=invoice.amount_cents, received_on=body.received_on,
                            receipt_type="payment", note=f"Invoice: {invoice.title}")
    session.add(income)
    session.flush()
    invoice.status, invoice.paid_income_id = "paid", income.id
    invoice.updated_at = datetime.now(timezone.utc)
    session.add(invoice)
    session.commit()
    session.refresh(invoice)
    return _invoice_json(session, invoice, crew_life.local_today(session))


@router.delete("/api/invoices/{invoice_id}", status_code=204)
def delete_invoice(invoice_id: int, session: Session = Depends(session_dep)):
    invoice = session.get(Invoice, invoice_id)
    if invoice is None:
        raise HTTPException(404, "Invoice not found")
    session.delete(invoice)
    session.commit()


@router.get("/api/money/tally")
def money_tally(session: Session = Depends(session_dep)):
    """The big tally: twelve months received, by month, by quest and by kind."""
    from .. import money_view
    return money_view.tally(session)


@router.get("/api/money/summary")
def money_summary(session: Session = Depends(session_dep)):
    """Where the money stands: received trend, target, and what is still owed."""
    today = crew_life.local_today(session)
    months = _monthly_received(session, 12, today)
    profile = session.get(FinancialProfile, 1) or FinancialProfile()
    average = three_month_average_cents(session, today)
    target = round(profile.replacement_income_target * 100) if profile.replacement_income_target else None
    invoices = list(session.exec(select(Invoice).where(Invoice.status == "sent")).all())
    by_project: dict[int, int] = {}
    year_ago = today - timedelta(days=365)
    for row in session.exec(select(ReceivedIncome).where(ReceivedIncome.received_on >= year_ago)).all():
        by_project[row.project_id] = by_project.get(row.project_id, 0) + row.amount_cents
    titles = {p.id: p.title for p in session.exec(select(Project)).all()}
    return {
        "months": months,
        "this_month_cents": months[-1]["received_cents"],
        "three_month_average_cents": average,
        "target_cents": target,
        "target_progress_percent": min(100, round(average * 100 / target)) if target else None,
        "monthly_expenses_cents": round(profile.monthly_expenses * 100) if profile.monthly_expenses else None,
        "outstanding_cents": sum(inv.amount_cents for inv in invoices),
        "overdue_cents": sum(inv.amount_cents for inv in invoices if inv.due_on and inv.due_on < today),
        "outstanding_count": len(invoices),
        "top_projects": sorted(({"project_id": pid, "title": titles.get(pid, "Deleted project"), "received_cents": cents}
                                for pid, cents in by_project.items()), key=lambda row: row["received_cents"], reverse=True)[:5],
    }


@router.post("/api/planning/week")
def plan_week(session: Session = Depends(session_dep)):
    return planning.plan_week(session)


@router.post("/api/planning/batches/{batch}/approve")
async def approve_plan(batch: str, body: PlanApprovalRequest, session: Session = Depends(session_dep)):
    """Approve some or all blocks in a plan; each approved block is written to the calendar."""
    blocks = list(session.exec(select(ProposedBlock).where(ProposedBlock.plan_batch == batch, ProposedBlock.status == "proposed")).all())
    chosen = [block for block in blocks if body.block_ids is None or block.id in body.block_ids]
    approved, failed = [], []
    for block in chosen:
        try:
            _ensure_block_available(session, block.start_at, block.end_at, ignore_block_id=block.id)
            uid = await asyncio.to_thread(calendar_service.create_event, block.title, block.start_at, block.end_at, block.reason)
        except Exception as exc:
            detail = getattr(exc, "detail", None) or str(exc)
            log.warning("Planned block %s was not added (%s)", block.id, type(exc).__name__)
            failed.append({"id": block.id, "title": block.title, "error": str(detail)[:240]})
            continue
        block.status, block.external_uid = "approved", uid
        calendar_service.remember_created_event(session, block, uid)
        block.updated_at = datetime.now(timezone.utc)
        session.add(block)
        session.commit()
        approved.append(block.id)
    return {"approved": approved, "failed": failed}


@router.post("/api/planning/batches/{batch}/dismiss")
def dismiss_plan(batch: str, session: Session = Depends(session_dep)):
    count = 0
    for block in session.exec(select(ProposedBlock).where(ProposedBlock.plan_batch == batch, ProposedBlock.status == "proposed")).all():
        block.status = "rejected"
        block.updated_at = datetime.now(timezone.utc)
        session.add(block)
        count += 1
    session.commit()
    return {"dismissed": count}


@router.post("/api/meetings/{meeting_id}/action-items/{index}/task", response_model=ProjectTask, status_code=201)
def meeting_action_to_task(meeting_id: int, index: int, body: ActionItemTaskRequest, session: Session = Depends(session_dep)):
    """Turn a meeting action item into a real project task."""
    import json
    from .. import tools
    meeting = session.get(Meeting, meeting_id)
    if meeting is None:
        raise HTTPException(404, "Meeting not found")
    items = json.loads(meeting.action_items or "[]")
    if not 0 <= index < len(items):
        raise HTTPException(404, "Action item not found")
    if session.get(Project, body.project_id) is None:
        raise HTTPException(422, "Choose an existing project.")
    return tools.create_project_task(session, body.project_id, ProjectTask(title=str(items[index])[:240], description=f"From meeting: {meeting.title}"), source="crew")
