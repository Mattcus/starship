"""Auth routes."""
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


_login_failures: dict[str, list[float]] = {}


_LOGIN_MAX_FAILURES = 5


_LOGIN_WINDOW_SECONDS = 15 * 60


@router.post("/api/login")
def login(body: LoginRequest, request: Request) -> dict:
    client = request.client.host if request.client else "unknown"
    now = time.monotonic()
    recent = [moment for moment in _login_failures.get(client, []) if now - moment < _LOGIN_WINDOW_SECONDS]
    if len(recent) >= _LOGIN_MAX_FAILURES:
        _login_failures[client] = recent
        raise HTTPException(status_code=429, detail="Too many sign-in attempts. Wait 15 minutes and try again.")
    expected = os.getenv("APP_PASSWORD", "")
    if not expected or not hmac.compare_digest(body.password.encode("utf-8"), expected.encode("utf-8")):
        _login_failures[client] = [*recent, now]
        raise HTTPException(status_code=401, detail="Incorrect password")
    _login_failures.pop(client, None)
    request.session["authenticated"] = True
    return {"ok": True}


@router.post("/api/logout", dependencies=[Depends(require_auth)])
def logout(request: Request) -> dict:
    request.session.clear()
    return {"ok": True}


@router.get("/api/session")
def session_status(request: Request) -> dict:
    return {"authenticated": not os.getenv("APP_PASSWORD") or bool(request.session.get("authenticated"))}

