"""Chat routes."""
import os
import asyncio
import hmac
import json
import logging
import secrets
import time
from pathlib import Path
from typing import Generator



from datetime import date, datetime, timedelta, timezone
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlmodel import Session, select
from starlette.middleware.sessions import SessionMiddleware

from ..db import engine, init_db
from ..models import CalendarEvent, CalendarSyncStatus, Contact, CrewMember, DailyBriefing, FinancialProfile, ReceivedIncome, Meeting, Memory, Nudge, NotificationSettings, Opportunity, OpportunitySource, Project, ProjectTask, ProposedBlock, ProactiveReview, PushSubscription, TeamChatMessage, UserProfile
from .. import runtime, tools
from .. import ai, crew_chat
from ..models import ChatMessage, ChatThread
from .. import team_chat
from .. import calendar_service, deep_reasoning, meetings, notifications, opportunity_service, opportunity_intelligence, scheduler, daily_briefings, execution
from fastapi import APIRouter

from .common import *  # noqa: F401,F403

router = APIRouter()


PAGE_SIZE = 40


def _page(session: Session, model, *conditions, before_id: int | None = None, limit: int = PAGE_SIZE) -> dict:
    """Newest-first page of a chat log, returned oldest-first for display.

    Every message stays stored; the client walks back with before_id.
    """
    limit = max(1, min(limit, 200))
    statement = select(model).where(*conditions)
    if before_id is not None:
        statement = statement.where(model.id < before_id)
    rows = list(session.exec(statement.order_by(model.id.desc()).limit(limit + 1)).all())
    return {"messages": list(reversed(rows[:limit])), "has_more": len(rows) > limit}


def _member_page(session: Session, thread: ChatThread, before_id: int | None = None) -> dict:
    return {"thread_id": thread.id, **_page(session, ChatMessage, ChatMessage.thread_id == thread.id, before_id=before_id)}


def _mark_thread_read(session: Session, thread: ChatThread) -> None:
    thread.last_read_at = datetime.now(timezone.utc)
    session.add(thread)
    session.commit()


@router.get("/api/conversations", dependencies=[Depends(require_auth)])
def conversations(session: Session = Depends(session_dep)):
    """Chat tabs: Main Chat plus one private thread per crew member, with unread counts."""
    def aware(value):
        return value.replace(tzinfo=timezone.utc) if value and value.tzinfo is None else value

    settings = notifications.settings_for(session)
    last_team = session.exec(select(TeamChatMessage).order_by(TeamChatMessage.id.desc()).limit(1)).first()
    recent = datetime.now(timezone.utc) - timedelta(hours=48)
    team_read = aware(settings.team_chat_last_read_at) or recent
    team_unread = session.exec(select(TeamChatMessage).where(
        TeamChatMessage.role == "assistant",
        *([TeamChatMessage.created_at > team_read] if team_read else []),
    )).all()
    rows = [{"key": "main", "title": "Main Chat", "member": None, "unread": len(team_unread),
             "last_message": last_team.content[:160] if last_team else "",
             "last_at": last_team.created_at.isoformat() if last_team else None}]
    for member in tools.list_crew(session):
        thread = session.exec(select(ChatThread).where(ChatThread.member_id == member.id)).first()
        last = unread = None
        if thread:
            last = session.exec(select(ChatMessage).where(ChatMessage.thread_id == thread.id).order_by(ChatMessage.id.desc()).limit(1)).first()
            read_at = aware(thread.last_read_at) or recent
            unread = len(session.exec(select(ChatMessage.id).where(
                ChatMessage.thread_id == thread.id, ChatMessage.role == "assistant",
                *([ChatMessage.created_at > read_at] if read_at else []),
            )).all())
        rows.append({"key": f"member-{member.id}", "title": member.name, "member": member.model_dump(mode="json"),
                     "unread": unread or 0, "last_message": last.content[:160] if last else "",
                     "last_at": last.created_at.isoformat() if last else None})
    return rows


@router.get("/api/chat/search", dependencies=[Depends(require_auth)])
def search_chat_history(q: str, limit: int = 40, session: Session = Depends(session_dep)):
    """Search the full private and Main Chat archive."""
    term = q.strip()
    if len(term) < 2:
        return []
    match = f"%{term}%"
    names = {thread.id: member.name for thread, member in session.exec(
        select(ChatThread, CrewMember).where(ChatThread.member_id == CrewMember.id)).all()}
    members = {thread.id: thread.member_id for thread in session.exec(select(ChatThread)).all()}
    hits = []
    for row in session.exec(select(ChatMessage).where(ChatMessage.content.ilike(match)).order_by(ChatMessage.id.desc()).limit(limit)).all():
        hits.append({"conversation": f"member-{members.get(row.thread_id)}", "conversation_title": names.get(row.thread_id, "Crew"),
                     "id": row.id, "speaker": "You" if row.role == "user" else names.get(row.thread_id, "Crew"),
                     "content": row.content[:400], "created_at": row.created_at.isoformat()})
    for row in session.exec(select(TeamChatMessage).where(TeamChatMessage.content.ilike(match)).order_by(TeamChatMessage.id.desc()).limit(limit)).all():
        hits.append({"conversation": "main", "conversation_title": "Main Chat", "id": row.id, "speaker": row.speaker,
                     "content": row.content[:400], "created_at": row.created_at.isoformat()})
    return sorted(hits, key=lambda item: item["created_at"], reverse=True)[:limit]


@router.get("/api/chat/members/{member_id}", dependencies=[Depends(require_auth)])
def get_member_chat(member_id: int, before_id: int | None = None, session: Session = Depends(session_dep)):
    member = tools.get_crew_member(session, member_id)
    if member is None:
        raise HTTPException(404, "Crew member not found")
    thread = crew_chat.thread_for_member(session, member)
    if before_id is None:
        _mark_thread_read(session, thread)
    return _member_page(session, thread, before_id)


@router.post("/api/chat/members/{member_id}", dependencies=[Depends(require_auth)])
async def post_member_chat(member_id: int, body: ChatSendRequest, background_tasks: BackgroundTasks, session: Session = Depends(session_dep)):
    member = tools.get_crew_member(session, member_id)
    if member is None:
        raise HTTPException(404, "Crew member not found")
    if not member.active:
        raise HTTPException(400, "This crew member is off duty")
    content = body.content.strip()
    if not content:
        raise HTTPException(422, "Message cannot be empty")
    if len(content) > 4000:
        raise HTTPException(422, "Message must be 4000 characters or fewer")
    thread = crew_chat.thread_for_member(session, member)
    messages = await crew_chat.send_message(session, member, thread, content)
    reply_text = _reply_text_after_user(messages, content, include_approvals=True)
    if reply_text:
        user_message = next((item for item in reversed(messages) if item.role == "user" and item.content == content), None)
        if user_message:
            key = f"member-chat-reply-{member.id}-{user_message.id}"
            if session.exec(select(Nudge).where(Nudge.source_key == key)).first() is None:
                session.add(Nudge(title=f"{member.name} replied", message=reply_text[:5000], kind="crew_chat", crew_member_id=member.id, source_key=key))
                session.commit()
        background_tasks.add_task(
            notifications.deliver_chat_reply,
            f"{member.name} replied",
            f"/?section=Chat&member={member.id}",
            body=reply_text,
            crew_member_id=member.id,
        )
    _mark_thread_read(session, thread)
    return _member_page(session, thread)


@router.post("/api/chat/approvals/{message_id}", dependencies=[Depends(require_auth)])
async def approve_chat_action(message_id: int, body: ApprovalRequest, background_tasks: BackgroundTasks, session: Session = Depends(session_dep)):
    message = session.get(ChatMessage, message_id)
    if message is None:
        raise HTTPException(404, "Proposal not found")
    if not message.approval_action:
        raise HTTPException(400, "This message has no proposed action")
    try:
        calendar_result = await _resolve_chat_calendar_action(session, message, body.approved, body.selected)
        if calendar_result is not None:
            return calendar_result
        resolved = crew_chat.resolve_approval(session, message, body.approved)
        action = json.loads(resolved.approval_action or "{}")
        if body.approved and action.get("tool") == "bring_in_crew":
            args = action.get("arguments", {})
            background_tasks.add_task(team_chat.handoff_replies, args.get("member_ids", []), args.get("summary", ""), args.get("from_member", ""))
        return resolved
    except ValueError as exc:
        session.rollback()
        raise HTTPException(409, str(exc)) from exc
    except Exception as exc:
        session.rollback()
        log.exception("Private chat approval failed for message %s", message_id)
        raise HTTPException(500, "Could not apply this proposal. The change was not saved; please review it and try again.") from exc


def _mark_team_read(session: Session) -> None:
    settings = notifications.settings_for(session)
    settings.team_chat_last_read_at = datetime.now(timezone.utc)
    session.add(settings)
    session.commit()


@router.get("/api/team-chat", dependencies=[Depends(require_auth)])
def get_team_chat(before_id: int | None = None, session: Session = Depends(session_dep)):
    if before_id is None:
        _mark_team_read(session)
    return _page(session, TeamChatMessage, before_id=before_id)


@router.post("/api/team-chat", dependencies=[Depends(require_auth)])
async def post_team_chat(body: TeamChatSendRequest, background_tasks: BackgroundTasks, session: Session = Depends(session_dep)):
    content = body.content.strip()
    if not content:
        raise HTTPException(422, "Message cannot be empty")
    if len(content) > 4000:
        raise HTTPException(422, "Message must be 4000 characters or fewer")
    if body.mode not in {"crew", "roundtable"}:
        raise HTTPException(422, "Mode must be crew or roundtable")
    messages = await team_chat.send_message(session, content, body.mode)
    reply_text = _reply_text_after_user(messages, content, include_speakers=True, include_approvals=True)
    if reply_text:
        user_message = next((item for item in reversed(messages) if item.role == "user" and item.content == content), None)
        if user_message:
            key = f"team-chat-reply-{user_message.id}"
            if session.exec(select(Nudge).where(Nudge.source_key == key)).first() is None:
                session.add(Nudge(title="Your crew replied", message=reply_text[:5000], kind="crew_chat", source_key=key))
                session.commit()
        background_tasks.add_task(notifications.deliver_chat_reply, "Your crew replied", "/?section=Chat", body=reply_text)
    _mark_team_read(session)
    return _page(session, TeamChatMessage)


@router.post("/api/team-chat/approvals/{message_id}", dependencies=[Depends(require_auth)])
async def approve_team_chat_action(message_id: int, body: ApprovalRequest, session: Session = Depends(session_dep)):
    message = session.get(TeamChatMessage, message_id)
    if message is None or not message.approval_action:
        raise HTTPException(404, "Proposal not found")
    try:
        calendar_result = await _resolve_chat_calendar_action(session, message, body.approved, body.selected)
        if calendar_result is not None:
            return calendar_result
        return team_chat.resolve_approval(session, message, body.approved)
    except ValueError as exc:
        session.rollback()
        raise HTTPException(409, str(exc)) from exc
    except Exception as exc:
        session.rollback()
        log.exception("Team chat approval failed for message %s", message_id)
        raise HTTPException(500, "Could not apply this proposal. The change was not saved; please review it and try again.") from exc



class LessRequest(BaseModel):
    message_id: int
    main_chat: bool = False


@router.post("/api/check-ins/less", dependencies=[Depends(require_auth)])
def less_of_this(body: LessRequest, session: Session = Depends(session_dep)):
    """Marcus wants fewer crew messages like this one."""
    from .. import crew_rhythm
    if body.main_chat:
        message = session.get(TeamChatMessage, body.message_id)
        speaker = message.speaker if message else ""
    else:
        message = session.get(ChatMessage, body.message_id)
        thread = session.get(ChatThread, message.thread_id) if message else None
        member = session.get(CrewMember, thread.member_id) if thread else None
        speaker = member.name if member else ""
    if message is None or message.role != "assistant":
        raise HTTPException(404, "Message not found")
    crew_rhythm.record_less(session, speaker, message.content)
    return {"ok": True}
