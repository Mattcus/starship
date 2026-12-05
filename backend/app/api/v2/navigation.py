"""Navigation for the iPhone app: the calendar, ghost blocks (accept, move, skip) and event detail.

Accepting a block uses the web app's own route, so it goes to Apple Calendar through the existing sync.
Every write is safe to repeat from the offline queue: answering a block that was already answered the
same way just returns it.
"""
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session

from ... import day_context, navigation, planning
from ...models import CalendarEvent, ProposedBlock
from .. import calendar as calendar_routes
from ..common import ApprovalRequest, _ensure_block_available, session_dep
from .auth import require_device

router = APIRouter(dependencies=[Depends(require_device)])


class MoveBody(BaseModel):
    start_at: datetime


@router.get("/api/v2/navigation")
def get_navigation(start: date | None = None, days: int = 7, session: Session = Depends(session_dep)):
    if not 1 <= days <= navigation.MAX_DAYS:
        raise HTTPException(422, f"days must be between 1 and {navigation.MAX_DAYS}")
    first = start or datetime.now(timezone.utc).astimezone(day_context.zone_for(session)).date()
    return navigation.agenda(session, first, days)


@router.get("/api/v2/events/{event_id}")
def get_event(event_id: int, session: Session = Depends(session_dep)):
    event = session.get(CalendarEvent, event_id)
    if event is None:
        raise HTTPException(404, "Event not found")
    return navigation.event_detail(session, event)


def _block(session: Session, block_id: int) -> ProposedBlock:
    block = session.get(ProposedBlock, block_id)
    if block is None:
        raise HTTPException(404, "Work block not found")
    return block


async def _answer(session: Session, block_id: int, approved: bool) -> dict:
    block = _block(session, block_id)
    wanted = "approved" if approved else "rejected"
    if block.status == wanted:
        return navigation.Agenda(session).block_json(block)
    if block.status != "proposed":
        raise HTTPException(409, "This work block has already been answered")
    block = await calendar_routes.resolve_calendar_block(block_id, ApprovalRequest(approved=approved), session)
    return navigation.Agenda(session).block_json(block)


@router.post("/api/v2/blocks/{block_id}/accept")
async def accept_block(block_id: int, session: Session = Depends(session_dep)):
    return await _answer(session, block_id, True)


@router.post("/api/v2/blocks/{block_id}/skip")
async def skip_block(block_id: int, session: Session = Depends(session_dep)):
    return await _answer(session, block_id, False)


@router.patch("/api/v2/blocks/{block_id}")
def move_block(block_id: int, body: MoveBody, session: Session = Depends(session_dep)):
    if body.start_at.tzinfo is None:
        raise HTTPException(422, "start_at needs a time zone")
    block = _block(session, block_id)
    if block.status != "proposed":
        raise HTTPException(409, "Only a suggested block can be moved")
    length = block.end_at - block.start_at
    _ensure_block_available(session, body.start_at, body.start_at + length, ignore_block_id=block.id)
    block = navigation.move_block(session, block, body.start_at)
    return navigation.Agenda(session).block_json(block)


@router.post("/api/v2/blocks/plan")
def suggest_blocks(session: Session = Depends(session_dep)):
    """Ask the planner (rules, no AI) to suggest work blocks for the coming week."""
    result = planning.plan_week(session)
    return {"created": len(result["blocks"]), "unplaced": len(result["unplaced"]), "held_back": result["held_back"],
            "free_hours": result["free_hours"], "calendar_fresh": result["calendar_fresh"]}
