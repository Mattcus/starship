"""The Comms room for the iPhone app. Every write is safe to repeat from the offline queue; only a caption draft uses AI."""
import logging
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from ... import comms, crew_life
from ...models import ContentChannel, ContentPost
from ..common import session_dep
from .auth import require_device

router = APIRouter(dependencies=[Depends(require_device)])
log = logging.getLogger(__name__)


class NewChannel(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    kind: str = "social"
    side: str = "personal"
    link: str = Field(default="", max_length=500)
    cadence: str = ""
    client_id: str = Field(default="", max_length=120)


class ChannelChange(BaseModel):
    name: str | None = Field(default=None, max_length=80)
    kind: str | None = None
    side: str | None = None
    link: str | None = Field(default=None, max_length=500)
    cadence: str | None = None
    status: str | None = None


class ChannelOrder(BaseModel):
    ids: list[int] = Field(max_length=200)


class NewIdea(BaseModel):
    title: str = Field(default="", max_length=200)
    notes: str = Field(default="", max_length=4000)
    side: str = "personal"
    origin: str = Field(default="typed", max_length=40)
    client_id: str = Field(default="", max_length=120)


class PlanBody(BaseModel):
    channel_ids: list[int] = Field(min_length=1, max_length=20)
    planned_on: date | None = None


class PostChange(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=4000)
    caption: str | None = Field(default=None, max_length=8000)
    status: str | None = None
    side: str | None = None
    channel_id: int | None = None
    planned_on: date | None = None
    posted_on: date | None = None
    post_url: str | None = Field(default=None, max_length=500)


def _channel(session: Session, channel_id: int) -> ContentChannel:
    row = session.get(ContentChannel, channel_id)
    if row is None:
        raise HTTPException(404, "Channel not found")
    return row


def _post(session: Session, post_id: int) -> ContentPost:
    row = session.get(ContentPost, post_id)
    if row is None:
        raise HTTPException(404, "Post not found")
    return row


def _screen(session: Session) -> dict:
    return comms.screen(session)


@router.get("/api/v2/comms")
def get_comms(session: Session = Depends(session_dep)):
    return _screen(session)


@router.post("/api/v2/comms/channels", status_code=201)
def add_channel(body: NewChannel, session: Session = Depends(session_dep)):
    try:
        comms.add_channel(session, **body.model_dump())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return _screen(session)


@router.patch("/api/v2/comms/channels/{channel_id}")
def edit_channel(channel_id: int, body: ChannelChange, session: Session = Depends(session_dep)):
    try:
        comms.edit_channel(session, _channel(session, channel_id), body.model_dump(exclude_unset=True))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return _screen(session)


@router.put("/api/v2/comms/channels/order")
def order_channels(body: ChannelOrder, session: Session = Depends(session_dep)):
    comms.reorder(session, body.ids)
    return _screen(session)


@router.post("/api/v2/comms/ideas", status_code=201)
def add_idea(body: NewIdea, session: Session = Depends(session_dep)):
    """Flag something post-worthy, from any room: typed, or a project, mission or inbox item."""
    try:
        post = comms.add_idea(session, **body.model_dump())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"id": post.id, "title": post.title, "status": post.status}


@router.post("/api/v2/comms/posts/{post_id}/plan")
def plan_post(post_id: int, body: PlanBody, session: Session = Depends(session_dep)):
    try:
        comms.plan(session, _post(session, post_id), body.channel_ids, body.planned_on)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return _screen(session)


@router.patch("/api/v2/comms/posts/{post_id}")
def edit_post(post_id: int, body: PostChange, session: Session = Depends(session_dep)):
    try:
        comms.edit_post(session, _post(session, post_id), body.model_dump(exclude_unset=True), crew_life.local_today(session))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return _screen(session)


@router.post("/api/v2/comms/posts/{post_id}/caption")
async def write_caption(post_id: int, session: Session = Depends(session_dep)):
    """Clara drafts a caption in Marcus's voice (within the caps). It replaces the saved caption; the phone asks first."""
    post = _post(session, post_id)
    try:
        text = await comms.write_caption(session, post)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        log.warning("Caption draft failed (%s)", type(exc).__name__)
        raise HTTPException(502, "Clara couldn't write this right now. Try again later, or write it yourself.") from exc
    comms.edit_post(session, post, {"caption": text, **({"status": "drafting"} if post.status == "idea" else {})},
                    crew_life.local_today(session))
    return _screen(session)
