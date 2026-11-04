"""Opportunities routes."""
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
from .. import applications, crew_life

router = APIRouter()


@router.get("/api/contacts", response_model=list[Contact], dependencies=[Depends(require_auth)])
def contacts(q: str = "", session: Session = Depends(session_dep)):
    return tools.list_contacts(session, q)


@router.post("/api/contacts", response_model=Contact, status_code=201, dependencies=[Depends(require_auth)])
def add_contact(body: Contact, session: Session = Depends(session_dep)):
    if not body.name.strip():
        raise HTTPException(422, "Contact name is required")
    try:
        return tools.create_contact(session, body)
    except ValueError as exc:
        raise HTTPException(422, "Contact dates must use YYYY-MM-DD format") from exc


@router.patch("/api/contacts/{contact_id}", response_model=Contact, dependencies=[Depends(require_auth)])
def edit_contact(contact_id: int, changes: dict, session: Session = Depends(session_dep)):
    try:
        contact = tools.update_contact(session, contact_id, changes)
    except ValueError as exc:
        raise HTTPException(422, "Contact dates must use YYYY-MM-DD format") from exc
    if contact is None:
        raise HTTPException(404, "Contact not found")
    return contact


@router.delete("/api/contacts/{contact_id}", status_code=204, dependencies=[Depends(require_auth)])
def remove_contact(contact_id: int, session: Session = Depends(session_dep)):
    if not tools.delete_contact(session, contact_id):
        raise HTTPException(404, "Contact not found")


@router.get("/api/opportunities", response_model=list[Opportunity], dependencies=[Depends(require_auth)])
def opportunities(q: str = "", session: Session = Depends(session_dep)):
    applications.close_expired(session, crew_life.local_today(session))
    return tools.list_opportunities(session, q)


@router.get("/api/opportunity-sources", dependencies=[Depends(require_auth)])
def opportunity_sources(session: Session = Depends(session_dep)):
    rows = session.exec(select(OpportunitySource).order_by(OpportunitySource.priority.desc(), OpportunitySource.name)).all()
    return [opportunity_intelligence.source_status(row) for row in rows]


@router.post("/api/opportunity-sources", status_code=201, dependencies=[Depends(require_auth)])
def add_opportunity_source(body: OpportunitySourceRequest, session: Session = Depends(session_dep)):
    data = body.model_dump(exclude_unset=True)
    if not data.get("name") or not data.get("canonical_url"):
        raise HTTPException(422, "A source name and public URL are required")
    try:
        data["canonical_url"] = opportunity_intelligence.canonicalize_url(data["canonical_url"])
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if data.get("collection_method", "page") not in {"page", "rss", "api", "search"}:
        raise HTTPException(422, "Unsupported collection method")
    existing = session.exec(select(OpportunitySource).where(OpportunitySource.canonical_url == data["canonical_url"])).first()
    if existing:
        raise HTTPException(409, "That source URL is already in the registry")
    for field in ("opportunity_types", "keywords", "project_tags"):
        data[field] = json.dumps(data.get(field) or [])
    source = OpportunitySource(**data, verification_state="unverified", confidence=0)
    session.add(source)
    session.commit()
    session.refresh(source)
    return opportunity_intelligence.source_status(source)


@router.patch("/api/opportunity-sources/{source_id}", dependencies=[Depends(require_auth)])
def edit_opportunity_source(source_id: int, body: OpportunitySourceRequest, session: Session = Depends(session_dep)):
    source = session.get(OpportunitySource, source_id)
    if not source:
        raise HTTPException(404, "Source not found")
    data = body.model_dump(exclude_unset=True)
    if "canonical_url" in data:
        try:
            data["canonical_url"] = opportunity_intelligence.canonicalize_url(data["canonical_url"])
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
    if "collection_method" in data and data["collection_method"] not in {"page", "rss", "api", "search"}:
        raise HTTPException(422, "Unsupported collection method")
    for field in ("opportunity_types", "keywords", "project_tags"):
        if field in data:
            data[field] = json.dumps(data[field] or [])
    for key, value in data.items():
        setattr(source, key, value)
    source.updated_at = datetime.now(timezone.utc)
    session.add(source)
    session.commit()
    session.refresh(source)
    return opportunity_intelligence.source_status(source)


@router.delete("/api/opportunity-sources/{source_id}", status_code=204, dependencies=[Depends(require_auth)])
def remove_opportunity_source(source_id: int, session: Session = Depends(session_dep)):
    source = session.get(OpportunitySource, source_id)
    if not source:
        raise HTTPException(404, "Source not found")
    linked = session.exec(select(Opportunity).where(Opportunity.source_id == source_id)).first()
    if linked:
        source.enabled = False
        source.updated_at = datetime.now(timezone.utc)
        session.add(source)
    else:
        session.delete(source)
    session.commit()


@router.post("/api/opportunity-sources/{source_id}/check", dependencies=[Depends(require_auth)])
async def check_opportunity_source(source_id: int, session: Session = Depends(session_dep)):
    try:
        report = await opportunity_intelligence.collect_due(session, force_source_id=source_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    return report


@router.post("/api/opportunity-sources/check-due", dependencies=[Depends(require_auth)])
async def check_due_opportunity_sources(session: Session = Depends(session_dep)):
    return await opportunity_intelligence.collect_due(session, max_sources=8)


@router.post("/api/opportunities", response_model=Opportunity, status_code=201, dependencies=[Depends(require_auth)])
def add_opportunity(body: Opportunity, session: Session = Depends(session_dep)):
    if not body.title.strip():
        raise HTTPException(422, "Opportunity title is required")
    if body.pipeline_stage not in {"new", "interested", "drafting", "applied", "follow_up", "closed", "declined", "archived"}:
        raise HTTPException(422, "Unsupported opportunity stage")
    if body.contact_id and not session.get(Contact, body.contact_id):
        raise HTTPException(422, "Linked contact was not found")
    if body.project_id and not session.get(Project, body.project_id):
        raise HTTPException(422, "Linked project was not found")
    try:
        return tools.create_opportunity(session, body)
    except ValueError as exc:
        raise HTTPException(422, "Opportunity dates must use YYYY-MM-DD format") from exc


@router.post("/api/opportunities/extract", dependencies=[Depends(require_auth)])
async def extract_opportunity(body: OpportunityExtractRequest, session: Session = Depends(session_dep)):
    try:
        return await opportunity_service.extract_opportunity(session, body.source_url, body.source_text)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        log.warning("Opportunity extraction failed (%s)", type(exc).__name__)
        raise HTTPException(502, "Could not extract opportunity details. Check that an AI model is available, or add the opportunity manually.") from exc


@router.patch("/api/opportunities/{opportunity_id}", response_model=Opportunity, dependencies=[Depends(require_auth)])
def edit_opportunity(opportunity_id: int, changes: dict, session: Session = Depends(session_dep)):
    if "pipeline_stage" in changes and changes["pipeline_stage"] not in {"new", "interested", "drafting", "applied", "follow_up", "closed", "declined", "archived"}:
        raise HTTPException(422, "Unsupported opportunity stage")
    if changes.get("contact_id") and not session.get(Contact, changes["contact_id"]):
        raise HTTPException(422, "Linked contact was not found")
    if changes.get("project_id") and not session.get(Project, changes["project_id"]):
        raise HTTPException(422, "Linked project was not found")
    # Moving a closed record back into the pipeline by hand clears why it closed, and keeps it open.
    if changes.get("pipeline_stage") and changes["pipeline_stage"] not in {"closed", "declined", "archived"}:
        current = session.get(Opportunity, opportunity_id)
        if current and current.pipeline_stage in {"closed", "declined", "archived"}:
            changes = {**changes, "closed_reason": "", "revisit_on": None, "auto_close_off": True}
    try:
        opportunity = tools.update_opportunity(session, opportunity_id, changes)
    except ValueError as exc:
        raise HTTPException(422, "Opportunity dates must use YYYY-MM-DD format") from exc
    if opportunity is None:
        raise HTTPException(404, "Opportunity not found")
    return opportunity


@router.delete("/api/opportunities/{opportunity_id}", status_code=204, dependencies=[Depends(require_auth)])
def remove_opportunity(opportunity_id: int, session: Session = Depends(session_dep)):
    if not tools.delete_opportunity(session, opportunity_id):
        raise HTTPException(404, "Opportunity not found")


@router.post("/api/opportunities/{opportunity_id}/draft", response_model=Opportunity, dependencies=[Depends(require_auth)])
async def draft_opportunity(opportunity_id: int, body: OpportunityDraftRequest, session: Session = Depends(session_dep)):
    opportunity = session.get(Opportunity, opportunity_id)
    if opportunity is None:
        raise HTTPException(404, "Opportunity not found")
    try:
        draft = await opportunity_service.generate_draft(session, opportunity, body.kind)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        log.warning("Opportunity draft failed (%s)", type(exc).__name__)
        raise HTTPException(502, "Could not generate the draft. Check that an AI model is available.") from exc
    field = "pitch_draft" if body.kind == "pitch" else "cover_letter_draft"
    updated = tools.update_opportunity(session, opportunity_id, {field: draft, "pipeline_stage": "drafting"})
    return updated


@router.get("/api/profile", response_model=UserProfile, dependencies=[Depends(require_auth)])
def get_profile(session: Session = Depends(session_dep)):
    profile = session.get(UserProfile, 1)
    if profile is None:
        profile = UserProfile()
        session.add(profile)
        session.commit()
        session.refresh(profile)
    return profile


@router.patch("/api/profile", response_model=UserProfile, dependencies=[Depends(require_auth)])
def save_profile(body: UserProfileRequest, session: Session = Depends(session_dep)):
    try:
        parsed_weights = json.loads(body.scoring_weights)
        if not isinstance(parsed_weights, dict) or set(parsed_weights) != {"financial", "flexibility", "skills", "strategic", "feasibility", "efficiency"}:
            raise ValueError
        if any(not isinstance(value, (int, float)) or value < 0 or value > 100 for value in parsed_weights.values()):
            raise ValueError
        opportunity_intelligence.normalized_weights(parsed_weights)
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        raise HTTPException(422, "Scoring weights must be valid JSON with financial, flexibility, skills, strategic, feasibility, and efficiency values.") from exc
    profile = session.get(UserProfile, 1) or UserProfile()
    for key, value in body.model_dump().items():
        setattr(profile, key, value)
    profile.updated_at = datetime.now(timezone.utc)
    session.add(profile)
    session.commit()
    session.refresh(profile)
    return profile

