"""The Bridge's inbox and suggestion answers for the iPhone app. Rules only; safe to repeat from the offline queue."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from ... import bridge_plan, crew_life, day_context, paid_work, quarters, rooms, shuttle, tools, vault
from ...models import Commitment, InboxItem, Invoice, Opportunity, Project, ProjectTask
from ..common import session_dep
from .auth import require_device

router = APIRouter(dependencies=[Depends(require_device)])


class CaptureBody(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    client_id: str = Field(default="", max_length=80)


class InboxChange(BaseModel):
    status: str | None = None
    room: str | None = None


class MissionBody(BaseModel):
    project_id: int


class Answer(BaseModel):
    key: str = Field(min_length=1, max_length=200)
    kind: str = Field(min_length=1, max_length=40)
    response: str
    mission_id: int | None = None
    commitment_id: int | None = None
    inbox_id: int | None = None
    opportunity_id: int | None = None
    invoice_id: int | None = None
    admin_id: int | None = None  # a Quarters life admin item
    quest_id: int | None = None  # for "bill": the project whose hours become an invoice draft


def _titles(session: Session) -> dict[int, str]:
    return {row.id: row.title for row in session.exec(select(Project)).all()}


def _item_or_404(session: Session, item_id: int) -> InboxItem:
    item = session.get(InboxItem, item_id)
    if item is None:
        raise HTTPException(404, "Inbox item not found")
    return item


@router.get("/api/v2/inbox")
def list_inbox(session: Session = Depends(session_dep)) -> list[dict]:
    titles = _titles(session)
    return [bridge_plan.inbox_json(item, titles) for item in bridge_plan.open_inbox(session, limit=100)]


@router.post("/api/v2/inbox", status_code=201)
def capture(body: CaptureBody, session: Session = Depends(session_dep)) -> dict:
    item = bridge_plan.capture(session, body.text, body.client_id)
    return bridge_plan.inbox_json(item, _titles(session))


@router.patch("/api/v2/inbox/{item_id}")
def change_inbox(item_id: int, body: InboxChange, session: Session = Depends(session_dep)) -> dict:
    item = _item_or_404(session, item_id)
    if body.status is not None:
        if body.status not in {"open", "done", "filed"}:
            raise HTTPException(422, "Status must be open, done or filed")
        item.status = body.status
    if body.room is not None:
        if body.room and body.room not in rooms.ROOM_KEYS:
            raise HTTPException(422, "Unknown room")
        item.room = body.room
        item.track = bridge_plan.ROOM_TRACKS.get(body.room, "life")
        if body.status is None and body.room:
            item.status = "filed"
    item.updated_at = datetime.now(timezone.utc)
    session.add(item)
    session.commit()
    return bridge_plan.inbox_json(item, _titles(session))


@router.post("/api/v2/inbox/{item_id}/mission")
def inbox_to_mission(item_id: int, body: MissionBody, session: Session = Depends(session_dep)) -> dict:
    item = _item_or_404(session, item_id)
    if session.get(Project, body.project_id) is None:
        raise HTTPException(404, "Project not found")
    if item.task_id is None:
        bridge_plan.make_mission(session, item, body.project_id)
    return bridge_plan.inbox_json(item, _titles(session))


@router.post("/api/v2/suggestions/answer")
def answer(body: Answer, session: Session = Depends(session_dep)) -> dict:
    """Done, later or skip on a Bridge suggestion. Done also does the thing: ticks the mission, commitment or inbox item."""
    today = crew_life.local_today(session)
    try:
        day_type = day_context.context(session)["day_type"]["key"]
    except Exception:  # the answer must still be kept if the day can't be worked out
        day_type = ""
    try:
        quietened = bridge_plan.record(session, body.key, body.kind, body.response, today, day_type)
    except ValueError as error:
        raise HTTPException(422, str(error))
    if body.response == "done":
        if body.mission_id:
            task = session.get(ProjectTask, body.mission_id)
            if task and task.status != "done":
                tools.update_project_task(session, task.id, {"status": "done"})
        if body.commitment_id:
            commitment = session.get(Commitment, body.commitment_id)
            if commitment:
                commitment.status = "done"
                session.add(commitment)
        if body.opportunity_id:
            opportunity = session.get(Opportunity, body.opportunity_id)
            if opportunity:
                shuttle.followed_up(session, opportunity)
        if body.invoice_id:
            invoice = session.get(Invoice, body.invoice_id)
            if invoice and invoice.status == "sent":
                vault.chased(session, invoice)
            elif invoice and invoice.status == "draft" and body.kind == "send_invoice":
                vault.edit_invoice(session, invoice, {"status": "sent"})
        if body.kind == "bill" and body.quest_id:
            try:
                paid_work.draft_from_hours(session, body.quest_id)
            except (LookupError, ValueError):
                pass  # already billed from the Vault
        if body.kind == "admin":
            quarters.done_from_key(session, body.key)
        if body.inbox_id:
            item = session.get(InboxItem, body.inbox_id)
            if item:
                item.status = "done"
                session.add(item)
        session.commit()
    return {"ok": True, "quietened": quietened}


@router.get("/api/v2/suggestions/quietened")
def quietened_list(session: Session = Depends(session_dep)) -> list[dict]:
    """Kinds of suggestion "not relevant" has quietened, by kind of day, so Settings can bring them back."""
    return bridge_plan.mutes(session)


@router.delete("/api/v2/suggestions/quietened/{key}")
def bring_back(key: str, session: Session = Depends(session_dep)) -> list[dict]:
    try:
        bridge_plan.unmute(session, key)
    except LookupError:
        raise HTTPException(404, "That isn't quietened")
    return bridge_plan.mutes(session)
