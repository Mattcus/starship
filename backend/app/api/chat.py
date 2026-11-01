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
from ..models import ChatMessage
from .. import team_chat
from .. import calendar_service, deep_reasoning, meetings, notifications, opportunity_service, opportunity_intelligence, scheduler, daily_briefings, execution
from fastapi import APIRouter

from .common import *  # noqa: F401,F403

router = APIRouter()


@router.get("/api/chat/members/{member_id}", dependencies=[Depends(require_auth)])
def get_member_chat(member_id: int, session: Session = Depends(session_dep)):
    member = tools.get_crew_member(session, member_id)
    if member is None:
        raise HTTPException(404, "Crew member not found")
    thread = crew_chat.thread_for_member(session, member)
    return {"thread_id": thread.id, "messages": crew_chat.get_messages(session, thread.id or 0)}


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
            f"/?section=Crew&member={member.id}",
            body=reply_text,
            crew_member_id=member.id,
        )
    return {"thread_id": thread.id, "messages": messages}


@router.post("/api/chat/approvals/{message_id}", dependencies=[Depends(require_auth)])
async def approve_chat_action(message_id: int, body: ApprovalRequest, session: Session = Depends(session_dep)):
    message = session.get(ChatMessage, message_id)
    if message is None:
        raise HTTPException(404, "Proposal not found")
    if not message.approval_action:
        raise HTTPException(400, "This message has no proposed action")
    try:
        calendar_result = await _resolve_chat_calendar_action(session, message, body.approved)
        if calendar_result is not None:
            return calendar_result
        return crew_chat.resolve_approval(session, message, body.approved)
    except ValueError as exc:
        session.rollback()
        raise HTTPException(409, str(exc)) from exc
    except Exception as exc:
        session.rollback()
        log.exception("Private chat approval failed for message %s", message_id)
        raise HTTPException(500, "Could not apply this proposal. The change was not saved; please review it and try again.") from exc


@router.get("/api/team-chat", response_model=list[TeamChatMessage], dependencies=[Depends(require_auth)])
def get_team_chat(session: Session = Depends(session_dep)):
    return team_chat.get_messages(session)


@router.post("/api/team-chat", response_model=list[TeamChatMessage], dependencies=[Depends(require_auth)])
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
        background_tasks.add_task(notifications.deliver_chat_reply, "Your crew replied", "/?section=Team%20Chat", body=reply_text)
    return messages


@router.post("/api/team-chat/approvals/{message_id}", dependencies=[Depends(require_auth)])
async def approve_team_chat_action(message_id: int, body: ApprovalRequest, session: Session = Depends(session_dep)):
    message = session.get(TeamChatMessage, message_id)
    if message is None or not message.approval_action:
        raise HTTPException(404, "Proposal not found")
    try:
        calendar_result = await _resolve_chat_calendar_action(session, message, body.approved)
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

