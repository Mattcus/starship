"""Goal rewards for the iPhone app (Phase 5, slice I): the trophy room, decorations he places in rooms, crew look
parts, and optional real treats. Trophies come from plain rules; every write here is Marcus's own tap."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session

from ... import rewards
from ..common import session_dep
from .auth import require_device

router = APIRouter(dependencies=[Depends(require_device)])


class PlaceIn(BaseModel):
    room: str = Field(default="", max_length=40)  # "" puts it away


class TreatsOn(BaseModel):
    on: bool


class TreatIn(BaseModel):
    id: int | None = None
    client_id: str = Field(default="", max_length=120)
    title: str = Field(default="", max_length=120)
    for_kind: str = "other"
    for_id: int | None = None
    for_title: str = Field(default="", max_length=160)
    cost_cents: int | None = None
    status: str | None = None


@router.get("/api/v2/rewards")
def rewards_screen(session: Session = Depends(session_dep)) -> dict:
    return rewards.screen(session)


@router.post("/api/v2/rewards/seen")
def seen(session: Session = Depends(session_dep)) -> dict:
    return {"marked": rewards.mark_seen(session)}


@router.put("/api/v2/rewards/decor/{key}")
def place(key: str, body: PlaceIn, session: Session = Depends(session_dep)) -> dict:
    try:
        row = rewards.place(session, key, body.room)
    except LookupError as error:
        raise HTTPException(404, str(error))
    except ValueError as error:
        raise HTTPException(422, str(error))
    return rewards.unlock_json(row)


@router.put("/api/v2/rewards/treats-on")
def treats_on(body: TreatsOn, session: Session = Depends(session_dep)) -> dict:
    return {"treats_on": rewards.set_treats(session, body.on).treats_on}


@router.put("/api/v2/rewards/treats")
def save_treat(body: TreatIn, session: Session = Depends(session_dep)) -> dict:
    try:
        row = rewards.save_treat(session, body.model_dump())
    except ValueError as error:
        raise HTTPException(422, str(error))
    return rewards.treat_json(row, rewards.budget(session, rewards.crew_life.local_today(session)))


@router.delete("/api/v2/rewards/treats/{key}")
def remove_treat(key: str, session: Session = Depends(session_dep)) -> dict:
    row = rewards.find_treat(session, key)
    if row is not None:
        rewards.remove_treat(session, row)
    return {"ok": True}
