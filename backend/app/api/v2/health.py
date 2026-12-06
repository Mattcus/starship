"""Apple Health daily totals for the iPhone app (Phase 4, slice C). Safe to resend from the offline queue."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session

from ... import health
from ..common import session_dep
from .auth import require_device

router = APIRouter(dependencies=[Depends(require_device)])


class HealthRow(BaseModel):
    day: date
    kind: str = Field(max_length=40)
    value: float


class HealthUpload(BaseModel):
    days: list[HealthRow] = Field(max_length=health.KEEP_DAYS * len(health.KINDS))
    source: str = "health"


@router.get("/api/v2/health")
def get_health(days: int = 14, session: Session = Depends(session_dep)) -> dict:
    return health.summary(session, max(1, min(days, health.KEEP_DAYS)))


@router.post("/api/v2/health/days")
def upload(body: HealthUpload, session: Session = Depends(session_dep)) -> dict:
    try:
        health.save_days(session, [row.model_dump() for row in body.days], body.source)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return health.summary(session)


@router.delete("/api/v2/health/samples")
def clear_samples(session: Session = Depends(session_dep)) -> dict:
    health.clear_samples(session)
    return health.summary(session)
