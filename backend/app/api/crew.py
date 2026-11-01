"""Crew routes."""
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
from .. import calendar_service, chat_model, deep_reasoning, meetings, notifications, opportunity_service, opportunity_intelligence, scheduler, daily_briefings, execution
from fastapi import APIRouter

from .common import *  # noqa: F401,F403

router = APIRouter()


@router.get("/api/crew", response_model=list[CrewMember], dependencies=[Depends(require_auth)])
def crew(session: Session = Depends(session_dep)):
    return tools.list_crew(session)


@router.get("/api/memories", response_model=list[Memory], dependencies=[Depends(require_auth)])
def memories(session: Session = Depends(session_dep)):
    return list(session.exec(select(Memory).order_by(Memory.importance.desc(), Memory.updated_at.desc())).all())


@router.post("/api/crew", response_model=CrewMember, status_code=201, dependencies=[Depends(require_auth)])
def add_crew_member(member: CrewMember, session: Session = Depends(session_dep)):
    member.id = None
    return tools.create_crew_member(session, member)


@router.get("/api/crew/{member_id}", response_model=CrewMember, dependencies=[Depends(require_auth)])
def crew_detail(member_id: int, session: Session = Depends(session_dep)):
    member = tools.get_crew_member(session, member_id)
    if member is None:
        raise HTTPException(404, "Crew member not found")
    return member


@router.patch("/api/crew/{member_id}", response_model=CrewMember, dependencies=[Depends(require_auth)])
def edit_crew_member(member_id: int, changes: dict, session: Session = Depends(session_dep)):
    if "color" in changes and not tools.HEX_COLOR.match(str(changes["color"] or "")):
        raise HTTPException(422, "Colour must be a hex value such as #FF8A24.")
    member = tools.update_crew_member(session, member_id, changes)
    if member is None:
        raise HTTPException(404, "Crew member not found")
    return member


@router.delete("/api/crew/{member_id}", status_code=204, dependencies=[Depends(require_auth)])
def remove_crew_member(member_id: int, session: Session = Depends(session_dep)):
    if not tools.delete_crew_member(session, member_id):
        raise HTTPException(404, "Crew member not found")


@router.get("/api/models/status", dependencies=[Depends(require_auth)])
def models_status(session: Session = Depends(session_dep)):
    return {**ai.provider_status(), "claude_usage": deep_reasoning.usage_status(session),
            "chat_model": chat_model.selected(session), "claude_available": chat_model.claude_available()}


@router.patch("/api/models/chat", dependencies=[Depends(require_auth)])
def set_chat_model(body: dict, session: Session = Depends(session_dep)):
    choice = str(body.get("chat_model", "")).strip().lower()
    if choice not in chat_model.CHOICES:
        raise HTTPException(422, "Choose claude or local.")
    settings = notifications.settings_for(session)
    settings.chat_model = choice
    session.add(settings)
    session.commit()
    return models_status(session)

