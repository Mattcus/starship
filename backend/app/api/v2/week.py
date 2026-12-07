"""The evening wrap and Sunday planning for the iPhone app (catch-up slice B). Plain rules, no AI.

Every write is safe to repeat from the offline queue.
"""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session

from ... import evening, week_plan
from ..common import session_dep
from .auth import require_device

router = APIRouter(dependencies=[Depends(require_device)])


class PlanChange(BaseModel):
    week_start: date
    focus_goal_ids: list[int] | None = None
    energy: int | None = None
    clear_energy: bool = False


def _monday(day: date) -> date:
    if day.weekday() != 0:
        raise HTTPException(422, "week_start must be a Monday")
    return day


@router.get("/api/v2/week-plan")
def get_week_plan(session: Session = Depends(session_dep)) -> dict:
    return week_plan.screen(session)


@router.put("/api/v2/week-plan")
def change_week_plan(body: PlanChange, session: Session = Depends(session_dep)) -> dict:
    try:
        row = week_plan.save(session, _monday(body.week_start), body.focus_goal_ids, body.energy, body.clear_energy)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return week_plan.plan_json(row, row.week_start)


@router.post("/api/v2/week-plan/{week_start}/lock")
def lock_week_plan(week_start: date, session: Session = Depends(session_dep)) -> dict:
    row = week_plan.lock(session, _monday(week_start))
    return week_plan.plan_json(row, row.week_start)


@router.post("/api/v2/evening/hide")
def hide_evening(session: Session = Depends(session_dep)) -> dict:
    evening.hide(session)
    return {"ok": True}
