"""Crew chat for the iPhone app: the same crew, approvals and Claude caps as the web app, shaped for the phone."""
import json
import re
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session

from ... import crew_chat, crew_view, tools
from ..chat import (approve_chat_action, approve_team_chat_action, conversations, get_member_chat, get_team_chat,
                    post_member_chat, post_team_chat)
from ..common import ApprovalRequest, ChatSendRequest, TeamChatSendRequest, session_dep
from .auth import require_device

router = APIRouter(dependencies=[Depends(require_device)])
_in_flight: set[str] = set()  # phone ids being answered right now (one server process), so a resend waits its turn


# The parts of a crew member's look (Phase 1 slice G). The phone owns the catalogue of options;
# the ship only checks the shape, so new options never need a server change.
LOOK_PARTS = ("skin", "face", "hair", "hair_color", "eyes", "brows", "eyewear", "facial_hair", "headwear",
              "collar", "collar_color", "background")
_OPTION = re.compile(r"^[a-z0-9_]{1,24}$")


class LookBody(BaseModel):
    spec: dict


class NameBody(BaseModel):
    name: str = Field(max_length=200)


def clean_look(spec: dict) -> dict:
    """Keep the known parts; refuse a value that isn't a short plain key."""
    look = {}
    for part in LOOK_PARTS:
        value = spec.get(part)
        if value is None:
            continue
        if not isinstance(value, str) or not _OPTION.match(value):
            raise HTTPException(422, f"{part} must be a short option name")
        look[part] = value
    return look


def _look(member) -> dict:
    try:
        spec = json.loads(member.avatar_spec or "{}")
    except (TypeError, ValueError):
        return {}
    return spec if isinstance(spec, dict) else {}


class SendBody(BaseModel):
    content: str = Field(min_length=1, max_length=4000)
    client_id: str = Field(default="", max_length=80)
    mode: str = "roundtable"  # main chat only: roundtable or crew


def _member(session: Session, key: str):
    try:
        member = tools.get_crew_member(session, int(key))
    except ValueError:
        member = None
    if member is None:
        raise HTTPException(404, "Crew member not found")
    return member


def _page(session: Session, key: str, before_id: int | None = None) -> dict:
    if key == "main":
        return crew_view.page_json(session, get_team_chat(before_id, session))
    member = _member(session, key)
    return crew_view.page_json(session, get_member_chat(member.id, before_id, session), member.name)


@router.get("/api/v2/crew")
def crew_list(session: Session = Depends(session_dep)) -> list[dict]:
    rows = conversations(session)
    for row in rows:
        row["key"] = "main" if row["key"] == "main" else str(row["member"]["id"])
        if row["member"]:
            member = row["member"]
            row["member"] = {key: member.get(key) for key in ("id", "name", "role", "seat", "color", "avatar", "home_room", "active")}
            found = tools.get_crew_member(session, member["id"])
            row["member"]["avatar_spec"] = _look(found) if found else {}
    return rows


@router.put("/api/v2/crew/{member_id}/look")
def save_look(member_id: int, body: LookBody, session: Session = Depends(session_dep)) -> dict:
    """Save a crew member's look from the avatar builder. Setting the same look twice is harmless."""
    member = _member(session, str(member_id))
    member.avatar_spec = json.dumps(clean_look(body.spec), sort_keys=True)
    member.updated_at = datetime.now(timezone.utc)
    session.add(member)
    session.commit()
    session.refresh(member)
    return {"id": member.id, "name": member.name, "role": member.role, "seat": member.seat, "color": member.color,
            "avatar_spec": _look(member)}


@router.put("/api/v2/crew/{member_id}/name")
def save_name(member_id: int, body: NameBody, session: Session = Depends(session_dep)) -> dict:
    """Rename a crew member from their look screen. Chats and history stay with them; resending is harmless."""
    member = _member(session, str(member_id))
    name = body.name.strip()[:100]
    if not name:
        raise HTTPException(422, "Give them a name.")
    if member.name != name:
        member.name = name
        member.updated_at = datetime.now(timezone.utc)
        session.add(member)
        session.commit()
        session.refresh(member)
    return {"id": member.id, "name": member.name, "role": member.role, "seat": member.seat, "color": member.color,
            "avatar_spec": _look(member)}


@router.get("/api/v2/chat/{key}")
def read_chat(key: str, before_id: int | None = None, session: Session = Depends(session_dep)) -> dict:
    return _page(session, key, before_id)


@router.post("/api/v2/chat/{key}")
async def send_chat(key: str, body: SendBody, background_tasks: BackgroundTasks, session: Session = Depends(session_dep)) -> dict:
    """Send a message. Safe to resend from the offline queue: a message with the same phone id is answered once."""
    if body.client_id in _in_flight or crew_view.sent_with(session, key, body.client_id):
        return _page(session, key)
    content = body.content.strip()
    member = None if key == "main" else _member(session, key)
    if body.client_id:
        _in_flight.add(body.client_id)
    try:
        if member is None:
            await post_team_chat(TeamChatSendRequest(content=content, mode=body.mode), background_tasks, session)
            crew_view.tag_sent(session, key, content, body.client_id)
        else:
            await post_member_chat(member.id, ChatSendRequest(content=content), background_tasks, session)
            crew_view.tag_sent(session, key, content, body.client_id, crew_chat.thread_for_member(session, member).id)
    finally:
        _in_flight.discard(body.client_id)
    return _page(session, key)


@router.post("/api/v2/chat/{key}/approvals/{message_id}")
async def answer_proposal(key: str, message_id: int, body: ApprovalRequest, background_tasks: BackgroundTasks,
                          session: Session = Depends(session_dep)) -> dict:
    if key == "main":
        await approve_team_chat_action(message_id, body, session)
    else:
        await approve_chat_action(message_id, body, background_tasks, session)
    return _page(session, key)
