"""Execution routes."""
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


@router.get("/api/execution/next-steps", dependencies=[Depends(require_auth)])
def get_next_steps(session: Session = Depends(session_dep)):
    return execution.next_steps(session)


@router.get("/api/execution/financial", dependencies=[Depends(require_auth)])
def get_financial_progress(session: Session = Depends(session_dep)):
    profile = session.get(FinancialProfile, 1)
    shipped = session.exec(select(Project).where(Project.status == "done")).all()
    active = session.exec(select(Project).where(Project.status == "active")).all()
    income = profile.creative_monthly_income if profile else None
    target = profile.replacement_income_target if profile else None
    target_progress = min(100, round(income * 100 / target)) if income is not None and target and target > 0 else None
    return {"profile": profile.model_dump(mode="json") if profile else FinancialProfile().model_dump(mode="json"),
            "shipped_works": len(shipped), "active_creative_work": len(active),
            "creative_income_target_progress": target_progress,
            "shipped_titles": [project.title for project in shipped]}


@router.patch("/api/execution/financial", dependencies=[Depends(require_auth)])
def save_financial_progress(body: FinancialProfileRequest, session: Session = Depends(session_dep)):
    profile = session.get(FinancialProfile, 1) or FinancialProfile()
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(profile, key, value)
    profile.updated_at = datetime.now(timezone.utc)
    session.add(profile)
    session.commit()
    session.refresh(profile)
    return profile.model_dump(mode="json")


@router.get("/api/execution/income", dependencies=[Depends(require_auth)])
def received_income(start_date: date | None = None, end_date: date | None = None, project_id: int | None = None,
                    session: Session = Depends(session_dep)):
    statement = select(ReceivedIncome).order_by(ReceivedIncome.received_on.desc(), ReceivedIncome.id.desc())
    if start_date:
        statement = statement.where(ReceivedIncome.received_on >= start_date)
    if end_date:
        statement = statement.where(ReceivedIncome.received_on <= end_date)
    if project_id:
        statement = statement.where(ReceivedIncome.project_id == project_id)
    entries = list(session.exec(statement).all())
    return {"entries": [_income_row(session, item) for item in entries],
            "total_cents": sum(item.amount_cents for item in entries)}


@router.post("/api/execution/income", status_code=201, dependencies=[Depends(require_auth)])
def add_received_income(body: ReceivedIncomeRequest, session: Session = Depends(session_dep)):
    project = session.get(Project, body.project_id)
    if project is None:
        raise HTTPException(404, "Choose an existing project for this payment.")
    entry = ReceivedIncome(project_id=body.project_id, amount_cents=round(body.amount * 100), received_on=body.received_on,
                           receipt_type=body.receipt_type, note=body.note.strip())
    session.add(entry)
    session.commit()
    session.refresh(entry)
    return _income_row(session, entry)


@router.delete("/api/execution/income/{income_id}", status_code=204, dependencies=[Depends(require_auth)])
def remove_received_income(income_id: int, session: Session = Depends(session_dep)):
    entry = session.get(ReceivedIncome, income_id)
    if entry is None:
        raise HTTPException(404, "Payment record not found.")
    session.delete(entry)
    session.commit()

