"""The Scout for the iPhone app: this week's picks, and choosing the Scout's name."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session

from ... import scout
from ..common import session_dep
from .auth import require_device

router = APIRouter(dependencies=[Depends(require_device)])


class ScoutName(BaseModel):
    name: str = Field(min_length=1, max_length=100)


@router.get("/api/v2/scout")
def picks(session: Session = Depends(session_dep)) -> dict:
    return scout.digest(session)


@router.delete("/api/v2/scout")
def stand_down(session: Session = Depends(session_dep)) -> dict:
    """Choose someone else: the current one stands down (kept, with their chats) and the seat is free. Safe to resend."""
    scout.stand_down(session)
    return scout.digest(session)


@router.post("/api/v2/scout")
def choose(body: ScoutName, session: Session = Depends(session_dep)) -> dict:
    """Bring the Scout aboard, or rename them. Safe to resend: there is only ever one Scout."""
    try:
        member = scout.hire(session, body.name)
    except ValueError as error:
        raise HTTPException(422, str(error))
    return scout.look(member)
