"""Paid hours, commissions and freedom milestones for the iPhone app (Phase 2, slice G). Every change returns the Vault screen."""
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from ... import crew_life, paid_work, vault
from ...models import Project, ProjectTask, WorkLog
from ..common import session_dep
from .auth import require_device
from .vault import MAX_CENTS

router = APIRouter(dependencies=[Depends(require_device)])


class Pay(BaseModel):
    paid_kind: str = Field(default="", max_length=20)
    rate_cents: int | None = Field(default=None, ge=0, le=MAX_CENTS)
    fee_cents: int | None = Field(default=None, ge=0, le=MAX_CENTS)
    stream_id: int | None = None


class Start(BaseModel):
    project_id: int
    task_id: int | None = None
    started_at: datetime | None = None
    client_id: str = Field(default="", max_length=80)


class Stop(BaseModel):
    client_id: str = Field(default="", max_length=80)
    ended_at: datetime | None = None


class NewHours(BaseModel):
    project_id: int
    task_id: int | None = None
    minutes: int = Field(gt=0, le=24 * 60)
    worked_on: date | None = None
    note: str = Field(default="", max_length=300)
    client_id: str = Field(default="", max_length=80)


class HoursChange(BaseModel):
    minutes: int | None = Field(default=None, gt=0, le=24 * 60)
    worked_on: date | None = None
    note: str | None = Field(default=None, max_length=300)


class NewMilestone(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    amount_cents: int = Field(gt=0, le=MAX_CENTS)
    due_on: date | None = None
    client_id: str = Field(default="", max_length=80)


class Freedom(BaseModel):
    savings_cents: int | None = Field(default=None, ge=0, le=MAX_CENTS)
    target_cents: int | None = Field(default=None, ge=0, le=MAX_CENTS)
    monthly_expenses_cents: int | None = Field(default=None, ge=0, le=MAX_CENTS)


def _get(session: Session, model, row_id: int, what: str):
    row = session.get(model, row_id)
    if row is None:
        raise HTTPException(404, f"{what} not found")
    return row


def _run(session: Session, action) -> dict:
    try:
        action()
    except LookupError as error:
        raise HTTPException(404, str(error).strip("'\""))
    except ValueError as error:
        raise HTTPException(422, str(error))
    return vault.screen(session)


@router.put("/api/v2/projects/{project_id}/pay")
def project_pay(project_id: int, body: Pay, session: Session = Depends(session_dep)) -> dict:
    row = _get(session, Project, project_id, "Project")
    return _run(session, lambda: paid_work.set_pay(session, row, body.model_dump(exclude_unset=True)))


@router.put("/api/v2/missions/{mission_id}/pay")
def mission_pay(mission_id: int, body: Pay, session: Session = Depends(session_dep)) -> dict:
    row = _get(session, ProjectTask, mission_id, "Mission")
    return _run(session, lambda: paid_work.set_pay(session, row, body.model_dump(exclude_unset=True)))


@router.post("/api/v2/work/start", status_code=201)
def start_timer(body: Start, session: Session = Depends(session_dep)) -> dict:
    return _run(session, lambda: paid_work.start(session, body.project_id, body.task_id, body.started_at, body.client_id))


@router.post("/api/v2/work/stop")
def stop_timer(body: Stop, session: Session = Depends(session_dep)) -> dict:
    """Stops the timer the phone started (by its id), or whichever is running."""
    def action():
        log = None
        if body.client_id:
            log = session.exec(select(WorkLog).where(WorkLog.client_id == body.client_id)).first()
        log = log or paid_work.running(session)
        if log is not None:
            paid_work.stop(session, log, body.ended_at)
    return _run(session, action)


@router.post("/api/v2/work", status_code=201)
def add_hours(body: NewHours, session: Session = Depends(session_dep)) -> dict:
    return _run(session, lambda: paid_work.add_hours(session, body.project_id, body.minutes, body.worked_on or crew_life.local_today(session),
                                                     body.task_id, body.note, body.client_id))


@router.patch("/api/v2/work/{log_id}")
def change_hours(log_id: int, body: HoursChange, session: Session = Depends(session_dep)) -> dict:
    row = _get(session, WorkLog, log_id, "Logged time")
    return _run(session, lambda: paid_work.edit_log(session, row, body.model_dump(exclude_unset=True)))


@router.delete("/api/v2/work/{log_id}")
def remove_hours(log_id: int, session: Session = Depends(session_dep)) -> dict:
    row = session.get(WorkLog, log_id)
    if row is None:  # already gone: a resent delete is fine
        return vault.screen(session)
    return _run(session, lambda: paid_work.remove_log(session, row))


@router.post("/api/v2/projects/{project_id}/bill", status_code=201)
def bill_hours(project_id: int, session: Session = Depends(session_dep)) -> dict:
    return _run(session, lambda: paid_work.draft_from_hours(session, project_id))


@router.post("/api/v2/projects/{project_id}/milestones", status_code=201)
def add_milestone(project_id: int, body: NewMilestone, session: Session = Depends(session_dep)) -> dict:
    return _run(session, lambda: paid_work.add_milestone(session, project_id, body.title, body.amount_cents, body.due_on, body.client_id))


@router.put("/api/v2/vault/freedom")
def set_freedom(body: Freedom, session: Session = Depends(session_dep)) -> dict:
    return _run(session, lambda: paid_work.set_freedom(session, body.model_dump(exclude_unset=True)))
