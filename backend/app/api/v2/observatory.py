"""The Observatory for the iPhone app (Phase 4, slice A). Every write is safe to repeat from the offline queue."""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session

from ... import observatory
from ..common import session_dep
from .auth import require_device

router = APIRouter(dependencies=[Depends(require_device)])


class CalmStart(BaseModel):
    kind: str = "hour"
    client_id: str = Field(default="", max_length=120)


class NewCheckIn(BaseModel):
    mood: int
    energy: int
    note: str = Field(default="", max_length=500)
    at: datetime | None = None  # when he tapped it, if it was queued offline
    client_id: str = Field(default="", max_length=120)


@router.get("/api/v2/observatory")
def get_observatory(session: Session = Depends(session_dep)) -> dict:
    return observatory.screen(session)


@router.post("/api/v2/observatory/calm")
def start_calm(body: CalmStart, session: Session = Depends(session_dep)) -> dict:
    try:
        observatory.start_calm(session, body.kind, body.client_id)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return observatory.screen(session)


@router.delete("/api/v2/observatory/calm")
def end_calm(session: Session = Depends(session_dep)) -> dict:
    observatory.end_calm(session)
    return observatory.screen(session)


@router.post("/api/v2/observatory/checkins")
def add_checkin(body: NewCheckIn, session: Session = Depends(session_dep)) -> dict:
    try:
        observatory.add_checkin(session, body.mood, body.energy, body.note, body.client_id, body.at)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return observatory.screen(session)
