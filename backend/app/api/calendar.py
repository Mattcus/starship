"""Calendar routes."""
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


@router.get("/api/calendar/status", dependencies=[Depends(require_auth)])
def calendar_status(session: Session = Depends(session_dep)):
    last_sync = session.exec(select(CalendarEvent).order_by(CalendarEvent.synced_at.desc())).first()
    calendar_config = calendar_service.configuration()
    return {"configured": calendar_service.configured(), "calendar_name": calendar_config["write_calendar_name"],
            "read_calendar_names": calendar_config["read_calendar_names"],
            "write_calendar_name": calendar_config["write_calendar_name"],
            "timezone": calendar_service.working_hours()["timezone"], "working_hours": calendar_service.working_hours(),
            "last_synced_at": last_sync.synced_at if last_sync else None}


@router.get("/api/calendar/events", response_model=list[CalendarEvent], dependencies=[Depends(require_auth)])
def calendar_events(start: datetime | None = None, end: datetime | None = None, session: Session = Depends(session_dep)):
    now = datetime.now().astimezone()
    start = start or now.replace(hour=0, minute=0, second=0, microsecond=0)
    end = end or start + timedelta(days=35)
    if end <= start:
        raise HTTPException(422, "Calendar end must be after start")
    return list(session.exec(select(CalendarEvent).where(CalendarEvent.start_at < end, CalendarEvent.end_at >= start).order_by(CalendarEvent.start_at)).all())


@router.post("/api/calendar/sync", dependencies=[Depends(require_auth)])
async def sync_calendar(start: datetime | None = None, end: datetime | None = None, session: Session = Depends(session_dep)):
    now = datetime.now(timezone.utc)
    start = start or now - timedelta(days=14)
    end = end or now + timedelta(days=60)
    if end <= start:
        raise HTTPException(422, "Calendar end must be after start")
    try:
        calendar_name, remote_events = await asyncio.to_thread(calendar_service.fetch_events, start, end)
    except RuntimeError as exc:
        raise HTTPException(502, str(exc)) from exc
    except Exception as exc:
        log.warning("Calendar sync failed (%s)", type(exc).__name__)
        raise HTTPException(502, f"Could not read calendar events from iCloud ({type(exc).__name__}). Try syncing again in a moment. Starship did not change any calendar entries.") from exc
    seen = set()
    synced_at = datetime.now(timezone.utc)
    for data in remote_events:
        seen.add(data["external_key"])
        existing = session.exec(select(CalendarEvent).where(CalendarEvent.external_key == data["external_key"])).first()
        if existing is None:
            existing = CalendarEvent(**data)
        else:
            for key, value in data.items():
                setattr(existing, key, value)
        existing.synced_at = synced_at
        session.add(existing)
    for cached in session.exec(select(CalendarEvent).where(CalendarEvent.start_at < end, CalendarEvent.end_at >= start)).all():
        if cached.external_key not in seen:
            session.delete(cached)
    sync_state = session.get(CalendarSyncStatus, 1) or CalendarSyncStatus()
    sync_state.synced_at = synced_at
    sync_state.calendar_name = calendar_name
    sync_state.event_count = len(remote_events)
    session.add(sync_state)
    session.commit()
    return {"ok": True, "calendar_name": calendar_name, "events": len(remote_events), "synced_at": synced_at}


@router.get("/api/calendar/availability", dependencies=[Depends(require_auth)])
def get_calendar_availability(start: datetime, end: datetime):
    if end <= start:
        raise HTTPException(422, "Calendar end must be after start")
    return calendar_service.availability(start, end)


@router.get("/api/calendar/blocks", response_model=list[ProposedBlock], dependencies=[Depends(require_auth)])
def calendar_blocks(session: Session = Depends(session_dep)):
    return list(session.exec(select(ProposedBlock).order_by(ProposedBlock.start_at)).all())


@router.post("/api/calendar/blocks", response_model=ProposedBlock, status_code=201, dependencies=[Depends(require_auth)])
def propose_calendar_block(body: ProposedBlockRequest, session: Session = Depends(session_dep)):
    _ensure_block_available(session, body.start_at, body.end_at)
    if body.project_id is not None and tools.get_project(session, body.project_id) is None:
        raise HTTPException(404, "Project not found")
    if body.task_id is not None:
        task = session.get(ProjectTask, body.task_id)
        if task is None or body.project_id != task.project_id:
            raise HTTPException(404, "Task not found in this project")
    block = ProposedBlock(**body.model_dump(), created_by="user")
    session.add(block)
    session.commit()
    session.refresh(block)
    return block


@router.post("/api/calendar/blocks/{block_id}/resolve", response_model=ProposedBlock, dependencies=[Depends(require_auth)])
async def resolve_calendar_block(block_id: int, body: ApprovalRequest, session: Session = Depends(session_dep)):
    block = session.get(ProposedBlock, block_id)
    if block is None:
        raise HTTPException(404, "Proposed block not found")
    if block.status != "proposed":
        raise HTTPException(409, "This work block has already been resolved")
    if body.approved:
        _ensure_block_available(session, block.start_at, block.end_at, ignore_block_id=block.id)
        try:
            uid = await asyncio.to_thread(calendar_service.create_event, block.title, block.start_at, block.end_at, block.reason)
        except RuntimeError as exc:
            raise HTTPException(502, str(exc)) from exc
        except Exception as exc:
            log.warning("Calendar event creation failed (%s)", type(exc).__name__)
            raise HTTPException(502, "Could not add this work block to iCloud Calendar. Check the connection and try again.") from exc
        block.status, block.external_uid = "approved", uid
    else:
        block.status = "rejected"
    block.updated_at = datetime.now(timezone.utc)
    session.add(block)
    session.commit()
    session.refresh(block)
    return block

