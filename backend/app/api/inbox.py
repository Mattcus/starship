"""Inbox routes."""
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


@router.get("/api/meetings", response_model=list[Meeting], dependencies=[Depends(require_auth)])
def get_meetings(session: Session = Depends(session_dep)):
    return meetings.list_meetings(session)


@router.post("/api/meetings", response_model=Meeting, status_code=201, dependencies=[Depends(require_auth)])
def add_meeting(body: MeetingCreateRequest, session: Session = Depends(session_dep)):
    if not body.title.strip():
        raise HTTPException(422, "Meeting title is required")
    try:
        return meetings.create_meeting(session, body.title, body.scheduled_at, body.recurrence, body.attendee_ids)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/api/meetings/{meeting_id}/run", response_model=Meeting, dependencies=[Depends(require_auth)])
async def run_meeting_now(meeting_id: int, session: Session = Depends(session_dep)):
    meeting = session.get(Meeting, meeting_id)
    if meeting is None:
        raise HTTPException(404, "Meeting not found")
    try:
        result = await meetings.run_meeting(session, meeting)
        if result.last_run_at:
            source_key = f"meeting-{result.id}-{result.last_run_at.strftime('%Y%m%dT%H%M%S')}"
            nudge = session.exec(select(Nudge).where(Nudge.source_key == source_key)).first()
            if nudge and not scheduler.in_quiet_hours(notifications.utcnow(), notifications.settings_for(session)):
                await notifications.deliver_nudge(nudge.id or 0)
        return result
    except Exception as exc:
        session.rollback()
        raise HTTPException(502, f"Meeting could not complete: {exc}") from exc


@router.delete("/api/meetings/{meeting_id}", status_code=204, dependencies=[Depends(require_auth)])
def cancel_meeting(meeting_id: int, session: Session = Depends(session_dep)):
    meeting = session.get(Meeting, meeting_id)
    if meeting is None:
        raise HTTPException(404, "Meeting not found")
    session.delete(meeting)
    session.commit()


@router.get("/api/nudges", response_model=list[Nudge], dependencies=[Depends(require_auth)])
def get_nudges(limit: int = 300, session: Session = Depends(session_dep)):
    return list(session.exec(select(Nudge).order_by(Nudge.created_at.desc()).limit(max(1, min(limit, 1000)))).all())


@router.post("/api/nudges/read-all", dependencies=[Depends(require_auth)])
def read_all_nudges(session: Session = Depends(session_dep)):
    rows = session.exec(select(Nudge).where(Nudge.status == "unread")).all()
    for nudge in rows:
        nudge.status = "read"
        session.add(nudge)
    session.commit()
    return {"updated": len(rows)}


@router.get("/api/daily-briefings", dependencies=[Depends(require_auth)])
def get_daily_briefings(limit: int = 60, session: Session = Depends(session_dep)):
    rows = session.exec(select(DailyBriefing).order_by(DailyBriefing.date_key.desc()).limit(max(1, min(limit, 180)))).all()
    return [daily_briefings.briefing_json(row) for row in rows]


@router.get("/api/daily-briefings/today", dependencies=[Depends(require_auth)])
async def get_today_briefing(background_tasks: BackgroundTasks, session: Session = Depends(session_dep)):
    row = await daily_briefings.create_daily_briefing(session, include_notes=False)
    if daily_briefings.notes_pending(row):
        background_tasks.add_task(daily_briefings.complete_pending_notes)
    return daily_briefings.briefing_json(row)


@router.post("/api/daily-briefings/today/refresh", dependencies=[Depends(require_auth)])
async def refresh_today_briefing(background_tasks: BackgroundTasks, session: Session = Depends(session_dep)):
    row = await daily_briefings.create_daily_briefing(session, force=True, include_notes=False)
    background_tasks.add_task(daily_briefings.complete_pending_notes, regenerate=True)
    return daily_briefings.briefing_json(row)


@router.get("/api/activity", dependencies=[Depends(require_auth)])
def get_activity(session: Session = Depends(session_dep)):
    sources = list(session.exec(select(OpportunitySource)).all())
    calendar_state = session.get(CalendarSyncStatus, 1)
    calendar_events = list(session.exec(select(CalendarEvent).order_by(CalendarEvent.synced_at.desc()).limit(1)).all())
    latest_review = session.exec(select(ProactiveReview).order_by(ProactiveReview.created_at.desc()).limit(1)).first()
    latest_briefing = session.exec(select(DailyBriefing).order_by(DailyBriefing.date_key.desc()).limit(1)).first()
    member = session.get(CrewMember, latest_review.crew_member_id) if latest_review else None
    active_crew_count = len(session.exec(select(CrewMember).where(CrewMember.active.is_(True))).all())
    enabled_sources = [source for source in sources if source.enabled]
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "calendar": {"configured": calendar_service.configured(),
                     "last_sync": calendar_state.synced_at.isoformat() if calendar_state else calendar_events[0].synced_at.isoformat() if calendar_events else None,
                     "event_count": calendar_state.event_count if calendar_state else len(calendar_events)},
        "opportunities": {"enabled": len(enabled_sources),
                           "healthy": sum(1 for source in enabled_sources if source.verification_state == "verified" and not source.last_error),
                           "errors": sum(1 for source in enabled_sources if bool(source.last_error)),
                           "last_check": max((source.last_checked_at for source in enabled_sources if source.last_checked_at), default=None).isoformat() if any(source.last_checked_at for source in enabled_sources) else None},
        "crew": {"active": active_crew_count,
                 "last_check": latest_review.created_at.isoformat() if latest_review else None,
                 "last_member": member.name if member else None,
                 "last_result": latest_review.result if latest_review else None},
        "briefing": {"date": latest_briefing.date_key, "updated_at": latest_briefing.updated_at.isoformat()} if latest_briefing else None,
    }


@router.patch("/api/nudges/{nudge_id}", response_model=Nudge, dependencies=[Depends(require_auth)])
def update_nudge(nudge_id: int, body: NudgeUpdateRequest, session: Session = Depends(session_dep)):
    nudge = session.get(Nudge, nudge_id)
    if nudge is None:
        raise HTTPException(404, "Reminder not found")
    if body.status not in {"unread", "read", "dismissed", "acted", "snoozed"}:
        raise HTTPException(422, "Unsupported reminder status")
    nudge.status = body.status
    nudge.snoozed_until = body.snooze_until if body.status == "snoozed" else None
    if body.status == "snoozed":
        nudge.push_sent_at = None
    session.add(nudge)
    session.commit()
    session.refresh(nudge)
    return nudge


@router.get("/api/notifications/status", dependencies=[Depends(require_auth)])
def get_notification_status(session: Session = Depends(session_dep)):
    public_key = notifications.public_vapid_key(session)
    return {**notifications.push_status(session), "public_key": public_key}


@router.patch("/api/notifications/settings", dependencies=[Depends(require_auth)])
def save_notification_settings(body: NotificationSettingsRequest, session: Session = Depends(session_dep)):
    changes = body.model_dump(exclude_unset=True)
    if "quiet_hours" in changes:
        try:
            start, end = changes["quiet_hours"].split("-", 1)
            datetime.strptime(start, "%H:%M")
            datetime.strptime(end, "%H:%M")
        except (ValueError, AttributeError):
            raise HTTPException(422, "Quiet hours must use HH:MM-HH:MM")
    if "timezone" in changes:
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
        try:
            ZoneInfo(changes["timezone"])
        except (ZoneInfoNotFoundError, TypeError):
            raise HTTPException(422, "Use a valid timezone such as Australia/Melbourne")
    settings = notifications.update_settings(session, changes)
    scheduler.reschedule_backup(settings.timezone)
    return notifications.push_status(session)


@router.post("/api/notifications/subscribe", dependencies=[Depends(require_auth)])
def subscribe_push(body: PushSubscriptionRequest, session: Session = Depends(session_dep)):
    try:
        notifications.save_subscription(session, body.subscription)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return notifications.push_status(session)


@router.post("/api/notifications/presence", dependencies=[Depends(require_auth)])
def notification_presence(body: DevicePresenceRequest, session: Session = Depends(session_dep)):
    return {"ok": notifications.set_device_active(session, body.endpoint, body.active)}


@router.delete("/api/notifications/subscribe", dependencies=[Depends(require_auth)])
def unsubscribe_push(body: PushSubscriptionRequest, session: Session = Depends(session_dep)):
    endpoint = body.subscription.get("endpoint", "")
    notifications.remove_subscription(session, endpoint)
    return notifications.push_status(session)


@router.post("/api/notifications/test", dependencies=[Depends(require_auth)])
async def test_push(session: Session = Depends(session_dep)):
    nudge = Nudge(title="Starship push test", message="Push notifications are connected to this device.", kind="test")
    session.add(nudge)
    session.commit()
    session.refresh(nudge)
    report = await notifications.deliver_nudge_report(nudge.id or 0, force=True)
    report["devices"] = notifications.push_status(session)["devices"]
    report["nudge_id"] = nudge.id
    return report

