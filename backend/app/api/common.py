"""Shared request models, dependencies and helpers for the API routes."""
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

log = logging.getLogger("app.main")

__all__ = ['session_dep', 'require_auth', 'LoginRequest', 'ChatSendRequest', 'TeamChatSendRequest', 'ProjectTaskRequest', 'ProposedBlockRequest', 'ApprovalRequest', 'MeetingCreateRequest', 'NudgeUpdateRequest', 'PushSubscriptionRequest', 'DevicePresenceRequest', 'NotificationSettingsRequest', 'OpportunityExtractRequest', 'OpportunityDraftRequest', 'UserProfileRequest', 'FinancialProfileRequest', 'ReceivedIncomeRequest', '_reply_text_after_user', 'OpportunitySourceRequest', '_income_row', '_ensure_block_available', '_resolve_chat_calendar_action', 'log']


def session_dep() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session


def require_auth(request: Request) -> None:
    password = os.getenv("APP_PASSWORD", "")
    if password and not request.session.get("authenticated"):
        raise HTTPException(status_code=401, detail="Sign in required")


class LoginRequest(BaseModel):
    password: str


class ChatSendRequest(BaseModel):
    content: str


class TeamChatSendRequest(BaseModel):
    content: str
    mode: str = "roundtable"


class ProjectTaskRequest(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    section: str = ""
    description: str = ""
    status: str = "todo"
    estimate_minutes: int | None = None
    due_date: date | None = None
    kind: str = ""  # "", "work" (one-off), "ongoing" or "fixed" (a booked date)
    start_time: str = ""


class ProposedBlockRequest(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    start_at: datetime
    end_at: datetime
    project_id: int | None = None
    task_id: int | None = None
    reason: str = ""


class ApprovalRequest(BaseModel):
    approved: bool
    selected: list[str] | None = None


class MeetingCreateRequest(BaseModel):
    title: str
    scheduled_at: datetime
    recurrence: str = "none"
    attendee_ids: list[int] = Field(default_factory=list)


class NudgeUpdateRequest(BaseModel):
    status: str
    snooze_until: datetime | None = None


class PushSubscriptionRequest(BaseModel):
    subscription: dict


class DevicePresenceRequest(BaseModel):
    endpoint: str
    active: bool


class NotificationSettingsRequest(BaseModel):
    enabled: bool | None = None
    quiet_hours: str | None = None
    timezone: str | None = None
    max_per_day: int | None = None


class OpportunityExtractRequest(BaseModel):
    source_url: str = ""
    source_text: str = Field(default="", max_length=14000)


class OpportunityDraftRequest(BaseModel):
    kind: str


class UserProfileRequest(BaseModel):
    name: str = ""
    bio: str = ""
    skills: str = ""
    portfolio_links: str = ""
    tone_preferences: str = ""
    location: str = "Melbourne, Victoria, Australia"
    geographic_preferences: str = ""
    professional_priorities: str = ""
    flexibility_preferences: str = ""
    scoring_weights: str = '{"financial":25,"flexibility":20,"skills":20,"strategic":15,"feasibility":10,"efficiency":10}'


class FinancialProfileRequest(BaseModel):
    current_monthly_income: float | None = Field(default=None, ge=0)
    creative_monthly_income: float | None = Field(default=None, ge=0)
    monthly_expenses: float | None = Field(default=None, ge=0)
    replacement_income_target: float | None = Field(default=None, ge=0)
    desired_employment_fraction: float | None = Field(default=None, ge=0, le=1)


class ReceivedIncomeRequest(BaseModel):
    project_id: int
    amount: float = Field(gt=0, le=100000000)
    received_on: date
    receipt_type: str = Field(default="payment", pattern="^(payment|deposit|milestone|royalty|product_sale|other)$")
    note: str = Field(default="", max_length=500)


def _reply_text_after_user(messages: list, user_content: str, *, include_speakers: bool = False, include_approvals: bool = False) -> str:
    """Find the successful assistant output for this exact persisted turn."""
    user_index = next((i for i in range(len(messages) - 1, -1, -1)
                       if messages[i].role == "user" and messages[i].content == user_content), None)
    if user_index is None:
        return ""
    replies = []
    for message in messages[user_index + 1:]:
        if message.role != "assistant":
            continue
        if message.content.startswith(("I couldn't reach an AI model", "I couldn't create a pending Starship proposal")):
            continue
        if getattr(message, "approval_action", "") and not include_approvals:
            continue
        speaker = getattr(message, "speaker", "") or ""
        approval_note = " · approval needed" if getattr(message, "approval_action", "") else ""
        text = message.content + approval_note
        replies.append(f"{speaker}: {text}" if include_speakers and speaker else text)
    return "\n".join(replies).strip()


class OpportunitySourceRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    canonical_url: str | None = None
    category: str | None = None
    subcategory: str | None = None
    geographic_scope: str | None = None
    opportunity_types: list[str] | None = None
    priority: int | None = Field(default=None, ge=1, le=5)
    collection_method: str | None = None
    feed_url: str | None = None
    api_url: str | None = None
    search_query: str | None = None
    auth_requirement: str | None = None
    polling_interval_hours: int | None = Field(default=None, ge=1, le=720)
    keywords: list[str] | None = None
    project_tags: list[str] | None = None
    matching_rules: str | None = None
    enabled: bool | None = None
    reliability: int | None = Field(default=None, ge=1, le=5)


def _income_row(session: Session, entry: ReceivedIncome) -> dict:
    project = session.get(Project, entry.project_id)
    return {"id": entry.id, "project_id": entry.project_id, "project_title": project.title if project else "Deleted project",
            "project_work_type": project.work_type if project else "unspecified", "amount_cents": entry.amount_cents,
            "currency": entry.currency, "received_on": entry.received_on.isoformat(), "receipt_type": entry.receipt_type,
            "note": entry.note, "created_at": entry.created_at.isoformat()}


def _ensure_block_available(session: Session, start_at: datetime, end_at: datetime, *, ignore_block_id: int | None = None) -> None:
    if end_at <= start_at:
        raise HTTPException(422, "A work block must end after it starts")
    event = session.exec(select(CalendarEvent).where(CalendarEvent.start_at < end_at, CalendarEvent.end_at > start_at,
                                                     calendar_service.busy_event_clause())).first()
    if event:
        raise HTTPException(409, f"That time overlaps with {event.title}.")
    block = session.exec(select(ProposedBlock).where(ProposedBlock.id != ignore_block_id, ProposedBlock.status.in_(["proposed", "approved"]), ProposedBlock.start_at < end_at, ProposedBlock.end_at > start_at)).first()
    if block:
        raise HTTPException(409, f"That time overlaps with the work block '{block.title}'.")


async def _resolve_chat_calendar_action(session: Session, message, approved: bool, selected: list[str] | None = None):
    """Resolve an approval card created by a team or private crew chat."""
    try:
        action = json.loads(message.approval_action or "{}")
    except json.JSONDecodeError:
        return None
    if action.get("tool") == "update_batch":
        from .. import big_updates
        return await big_updates.resolve(session, message, approved, selected)
    if action.get("tool") == "plan_day":
        from .. import day_plan
        return await day_plan.resolve(session, message, approved, selected)
    if action.get("tool") != "approve_calendar_block":
        return None
    if message.approval_status != "pending":
        raise HTTPException(409, "This calendar proposal has already been resolved.")
    block_id = action.get("arguments", {}).get("block_id")
    block = session.get(ProposedBlock, block_id) if block_id is not None else None
    if block is None or block.status != "proposed":
        raise HTTPException(409, "This calendar proposal is no longer pending.")
    if approved:
        _ensure_block_available(session, block.start_at, block.end_at, ignore_block_id=block.id)
        try:
            uid = await asyncio.to_thread(calendar_service.create_event, block.title, block.start_at, block.end_at, block.reason)
        except RuntimeError as exc:
            raise HTTPException(502, str(exc)) from exc
        except Exception as exc:
            log.warning("Calendar event creation from chat failed (%s)", type(exc).__name__)
            raise HTTPException(502, "Could not add this event to the Starship calendar. Check the calendar connection and try again.") from exc
        block.status, block.external_uid = "approved", uid
        calendar_service.remember_created_event(session, block, uid)
        message.approval_status = "approved"
        message.content += " — approved and added to your Starship calendar."
    else:
        block.status = "rejected"
        message.approval_status = "rejected"
        message.content += " — dismissed."
    block.updated_at = datetime.now(timezone.utc)
    session.add(block)
    session.add(message)
    session.commit()
    session.refresh(message)
    return message

