"""The Shuttle for the iPhone app: the pipeline board, one opportunity, and moving it along.

Every write is safe to repeat from the offline queue. Only "fill in from a link" and "write a draft" use AI (within the caps).
Drafts are never sent by the app: Marcus edits, copies or shares them himself.
"""
import logging
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session

from ... import applications, crew_life, opportunity_service, shuttle
from ...models import Opportunity
from ..common import session_dep
from .auth import require_device

log = logging.getLogger(__name__)
router = APIRouter(dependencies=[Depends(require_device)])

KINDS = {"job", "freelance", "outreach", "event", "development", "press", "marketing", "interview", "tool", "other"}


class NewOpportunity(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    organisation: str = Field(default="", max_length=200)
    source_url: str = Field(default="", max_length=1000)
    description: str = Field(default="", max_length=6000)
    opportunity_type: str = "other"
    deadline: date | None = None
    event_date: date | None = None
    notes: str = Field(default="", max_length=4000)
    client_id: str = Field(default="", max_length=80)


class Move(BaseModel):
    to: str


class Outcome(BaseModel):
    outcome: str
    value_cents: int | None = Field(default=None, ge=0)
    note: str = Field(default="", max_length=600)


class Park(BaseModel):
    revisit_on: date | None = None
    reason: str = Field(default="", max_length=300)


class DraftKind(BaseModel):
    kind: str


class DraftText(BaseModel):
    kind: str
    text: str = Field(default="", max_length=12000)


class Link(BaseModel):
    source_url: str = Field(min_length=4, max_length=1000)


def _item(session: Session, opportunity_id: int) -> Opportunity:
    item = session.get(Opportunity, opportunity_id)
    if item is None:
        raise HTTPException(404, "Opportunity not found")
    return item


@router.get("/api/v2/shuttle")
def get_board(session: Session = Depends(session_dep)):
    return shuttle.board(session)


@router.post("/api/v2/shuttle/opportunities", status_code=201)
def add_opportunity(body: NewOpportunity, session: Session = Depends(session_dep)):
    if body.opportunity_type not in KINDS:
        raise HTTPException(422, "Unknown kind of opportunity")
    item = shuttle.add(session, **body.model_dump())
    return shuttle.detail(session, item)


@router.post("/api/v2/shuttle/extract")
async def fill_in_from_link(body: Link, session: Session = Depends(session_dep)):
    """Read a public page and suggest the details. Nothing is saved: Marcus checks them and adds it himself."""
    try:
        return await opportunity_service.extract_opportunity(session, body.source_url, "")
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        log.warning("Shuttle extract failed (%s)", type(exc).__name__)
        raise HTTPException(502, "Couldn't read that link right now. Fill in the details yourself.") from exc


@router.get("/api/v2/shuttle/opportunities/{opportunity_id}")
def get_opportunity(opportunity_id: int, session: Session = Depends(session_dep)):
    return shuttle.detail(session, _item(session, opportunity_id))


@router.post("/api/v2/shuttle/opportunities/{opportunity_id}/move")
def move_opportunity(opportunity_id: int, body: Move, session: Session = Depends(session_dep)):
    try:
        item = shuttle.move(session, _item(session, opportunity_id), body.to)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return shuttle.detail(session, item)


@router.post("/api/v2/shuttle/opportunities/{opportunity_id}/outcome")
def record_outcome(opportunity_id: int, body: Outcome, session: Session = Depends(session_dep)):
    try:
        item = applications.record_outcome(session, _item(session, opportunity_id), body.outcome, crew_life.local_today(session),
                                           body.note, body.value_cents)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return shuttle.detail(session, item)


@router.post("/api/v2/shuttle/opportunities/{opportunity_id}/park")
def park(opportunity_id: int, body: Park, session: Session = Depends(session_dep)):
    item = applications.not_this_time(session, _item(session, opportunity_id), body.reason, body.revisit_on)
    return shuttle.detail(session, item)


@router.post("/api/v2/shuttle/opportunities/{opportunity_id}/reopen")
def reopen(opportunity_id: int, session: Session = Depends(session_dep)):
    item = _item(session, opportunity_id)
    if item.pipeline_stage in shuttle.CLOSED_SERVER:  # resending a reopen does nothing
        item = applications.reopen(session, item)
    return shuttle.detail(session, item)


@router.post("/api/v2/shuttle/opportunities/{opportunity_id}/draft")
async def write_draft(opportunity_id: int, body: DraftKind, session: Session = Depends(session_dep)):
    """The crew writes a pitch or cover letter from the bio library. Replaces the saved draft; the phone asks first."""
    item = _item(session, opportunity_id)
    if body.kind not in shuttle.DRAFT_FIELDS:
        raise HTTPException(422, "Choose pitch or cover_letter")
    try:
        text = await opportunity_service.generate_draft(session, item, body.kind)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        log.warning("Shuttle draft failed (%s)", type(exc).__name__)
        raise HTTPException(502, "The crew couldn't write this right now. Try again later, or write it yourself.") from exc
    return shuttle.detail(session, shuttle.save_draft(session, item, body.kind, text))


@router.put("/api/v2/shuttle/opportunities/{opportunity_id}/draft")
def save_draft(opportunity_id: int, body: DraftText, session: Session = Depends(session_dep)):
    """Marcus's own edits. No AI; safe to resend."""
    item = _item(session, opportunity_id)
    if body.kind not in shuttle.DRAFT_FIELDS:
        raise HTTPException(422, "Choose pitch or cover_letter")
    return shuttle.detail(session, shuttle.save_draft(session, item, body.kind, body.text))
