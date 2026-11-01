"""Flammington Ship API."""
import os
import asyncio
import hmac
import json
import logging
import secrets
import time
from pathlib import Path
from typing import Generator

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from datetime import date, datetime, timedelta, timezone
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlmodel import Session, select
from starlette.middleware.sessions import SessionMiddleware

from .db import engine, init_db
from .models import CalendarEvent, CalendarSyncStatus, Contact, CrewMember, DailyBriefing, FinancialProfile, ReceivedIncome, Meeting, Memory, Nudge, NotificationSettings, Opportunity, OpportunitySource, Project, ProjectTask, ProposedBlock, ProactiveReview, PushSubscription, TeamChatMessage, UserProfile
from . import runtime, tools
from . import ai, crew_chat
from .models import ChatMessage
from . import team_chat
from . import calendar_service, deep_reasoning, meetings, notifications, opportunity_service, opportunity_intelligence, scheduler, daily_briefings, execution

app = FastAPI(title="Flammington Ship", version="0.1.0")
log = logging.getLogger(__name__)


def _session_secret() -> str:
    """Use SESSION_SECRET, or a private generated key when it is missing or a placeholder."""
    configured = os.getenv("SESSION_SECRET", "").strip()
    if configured and configured not in {"replace-with-a-random-secret", "local-dev-change-this"}:
        return configured
    # A publicly known signing key would let anyone forge a signed-in cookie.
    secret_file = Path(__file__).resolve().parents[1] / ".session-secret"
    try:
        stored = secret_file.read_text().strip()
        if len(stored) >= 32:
            return stored
    except FileNotFoundError:
        pass
    generated = secrets.token_urlsafe(48)
    secret_file.write_text(generated)
    secret_file.chmod(0o600)
    log.warning("SESSION_SECRET is missing or a placeholder; generated a private key in %s", secret_file.name)
    return generated


app.add_middleware(SessionMiddleware, secret_key=_session_secret(), https_only=os.getenv("COOKIE_HTTPS_ONLY", "false").lower() == "true", same_site="lax")


@app.on_event("startup")
def startup() -> None:
    init_db()
    with Session(engine) as session:
        tools.sync_all_project_memories(session)
        opportunity_intelligence.seed_profile(session)
        opportunity_intelligence.seed_sources(session)
    if not runtime.preview_mode():
        scheduler.start_scheduler()


@app.on_event("shutdown")
def shutdown() -> None:
    scheduler.stop_scheduler()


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


class ProposedBlockRequest(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    start_at: datetime
    end_at: datetime
    project_id: int | None = None
    task_id: int | None = None
    reason: str = ""


class ApprovalRequest(BaseModel):
    approved: bool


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


_LOGIN_WINDOW_SECONDS = 15 * 60
_LOGIN_MAX_FAILURES = 5
_login_failures: dict[str, list[float]] = {}


@app.post("/api/login")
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


@app.post("/api/logout", dependencies=[Depends(require_auth)])
def logout(request: Request) -> dict:
    request.session.clear()
    return {"ok": True}


@app.get("/api/session")
def session_status(request: Request) -> dict:
    return {"authenticated": not os.getenv("APP_PASSWORD") or bool(request.session.get("authenticated"))}


@app.get("/api/projects", response_model=list[Project], dependencies=[Depends(require_auth)])
def projects(session: Session = Depends(session_dep)):
    return tools.list_projects(session)


@app.get("/api/execution/next-steps", dependencies=[Depends(require_auth)])
def get_next_steps(session: Session = Depends(session_dep)):
    return execution.next_steps(session)


@app.get("/api/execution/financial", dependencies=[Depends(require_auth)])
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


@app.patch("/api/execution/financial", dependencies=[Depends(require_auth)])
def save_financial_progress(body: FinancialProfileRequest, session: Session = Depends(session_dep)):
    profile = session.get(FinancialProfile, 1) or FinancialProfile()
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(profile, key, value)
    profile.updated_at = datetime.now(timezone.utc)
    session.add(profile)
    session.commit()
    session.refresh(profile)
    return profile.model_dump(mode="json")


def _income_row(session: Session, entry: ReceivedIncome) -> dict:
    project = session.get(Project, entry.project_id)
    return {"id": entry.id, "project_id": entry.project_id, "project_title": project.title if project else "Deleted project",
            "project_work_type": project.work_type if project else "unspecified", "amount_cents": entry.amount_cents,
            "currency": entry.currency, "received_on": entry.received_on.isoformat(), "receipt_type": entry.receipt_type,
            "note": entry.note, "created_at": entry.created_at.isoformat()}


@app.get("/api/execution/income", dependencies=[Depends(require_auth)])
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


@app.post("/api/execution/income", status_code=201, dependencies=[Depends(require_auth)])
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


@app.delete("/api/execution/income/{income_id}", status_code=204, dependencies=[Depends(require_auth)])
def remove_received_income(income_id: int, session: Session = Depends(session_dep)):
    entry = session.get(ReceivedIncome, income_id)
    if entry is None:
        raise HTTPException(404, "Payment record not found.")
    session.delete(entry)
    session.commit()


@app.post("/api/projects", response_model=Project, status_code=201, dependencies=[Depends(require_auth)])
def add_project(project: Project, session: Session = Depends(session_dep)):
    project.id = None
    return tools.create_project(session, project)


@app.get("/api/projects/{project_id}", response_model=Project, dependencies=[Depends(require_auth)])
def project_detail(project_id: int, session: Session = Depends(session_dep)):
    project = tools.get_project(session, project_id)
    if project is None:
        raise HTTPException(404, "Project not found")
    return project


@app.patch("/api/projects/{project_id}", response_model=Project, dependencies=[Depends(require_auth)])
def edit_project(project_id: int, changes: dict, session: Session = Depends(session_dep)):
    try:
        project = tools.update_project(session, project_id, changes)
    except ValueError as exc:
        raise HTTPException(422, "Deadline must be a valid date in YYYY-MM-DD format") from exc
    if project is None:
        raise HTTPException(404, "Project not found")
    return project


@app.get("/api/projects/{project_id}/tasks", response_model=list[ProjectTask], dependencies=[Depends(require_auth)])
def project_tasks(project_id: int, session: Session = Depends(session_dep)):
    if tools.get_project(session, project_id) is None:
        raise HTTPException(404, "Project not found")
    return tools.list_project_tasks(session, project_id)


@app.post("/api/projects/{project_id}/tasks", response_model=ProjectTask, status_code=201, dependencies=[Depends(require_auth)])
def add_project_task(project_id: int, body: ProjectTaskRequest, session: Session = Depends(session_dep)):
    if body.status not in {"todo", "in_progress", "blocked", "done"}:
        raise HTTPException(422, "Unsupported task status")
    try:
        return tools.create_project_task(session, project_id, ProjectTask(**body.model_dump()), source="user")
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.patch("/api/project-tasks/{task_id}", response_model=ProjectTask, dependencies=[Depends(require_auth)])
def edit_project_task(task_id: int, changes: dict, session: Session = Depends(session_dep)):
    if "status" in changes and changes["status"] not in {"todo", "in_progress", "blocked", "done"}:
        raise HTTPException(422, "Unsupported task status")
    try:
        task = tools.update_project_task(session, task_id, changes)
    except ValueError as exc:
        raise HTTPException(422, "Due date must be a valid date in YYYY-MM-DD format") from exc
    if task is None:
        raise HTTPException(404, "Task not found")
    return task


@app.delete("/api/project-tasks/{task_id}", status_code=204, dependencies=[Depends(require_auth)])
def remove_project_task(task_id: int, session: Session = Depends(session_dep)):
    if not tools.delete_project_task(session, task_id):
        raise HTTPException(404, "Task not found")


@app.get("/api/contacts", response_model=list[Contact], dependencies=[Depends(require_auth)])
def contacts(q: str = "", session: Session = Depends(session_dep)):
    return tools.list_contacts(session, q)


@app.post("/api/contacts", response_model=Contact, status_code=201, dependencies=[Depends(require_auth)])
def add_contact(body: Contact, session: Session = Depends(session_dep)):
    if not body.name.strip():
        raise HTTPException(422, "Contact name is required")
    return tools.create_contact(session, body)


@app.patch("/api/contacts/{contact_id}", response_model=Contact, dependencies=[Depends(require_auth)])
def edit_contact(contact_id: int, changes: dict, session: Session = Depends(session_dep)):
    contact = tools.update_contact(session, contact_id, changes)
    if contact is None:
        raise HTTPException(404, "Contact not found")
    return contact


@app.delete("/api/contacts/{contact_id}", status_code=204, dependencies=[Depends(require_auth)])
def remove_contact(contact_id: int, session: Session = Depends(session_dep)):
    if not tools.delete_contact(session, contact_id):
        raise HTTPException(404, "Contact not found")


@app.get("/api/opportunities", response_model=list[Opportunity], dependencies=[Depends(require_auth)])
def opportunities(q: str = "", session: Session = Depends(session_dep)):
    return tools.list_opportunities(session, q)


@app.get("/api/opportunity-sources", dependencies=[Depends(require_auth)])
def opportunity_sources(session: Session = Depends(session_dep)):
    rows = session.exec(select(OpportunitySource).order_by(OpportunitySource.priority.desc(), OpportunitySource.name)).all()
    return [opportunity_intelligence.source_status(row) for row in rows]


@app.post("/api/opportunity-sources", status_code=201, dependencies=[Depends(require_auth)])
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


@app.patch("/api/opportunity-sources/{source_id}", dependencies=[Depends(require_auth)])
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


@app.delete("/api/opportunity-sources/{source_id}", status_code=204, dependencies=[Depends(require_auth)])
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


@app.post("/api/opportunity-sources/{source_id}/check", dependencies=[Depends(require_auth)])
async def check_opportunity_source(source_id: int, session: Session = Depends(session_dep)):
    try:
        report = await opportunity_intelligence.collect_due(session, force_source_id=source_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    return report


@app.post("/api/opportunity-sources/check-due", dependencies=[Depends(require_auth)])
async def check_due_opportunity_sources(session: Session = Depends(session_dep)):
    return await opportunity_intelligence.collect_due(session, max_sources=8)


@app.post("/api/opportunities", response_model=Opportunity, status_code=201, dependencies=[Depends(require_auth)])
def add_opportunity(body: Opportunity, session: Session = Depends(session_dep)):
    if not body.title.strip():
        raise HTTPException(422, "Opportunity title is required")
    if body.pipeline_stage not in {"new", "interested", "drafting", "applied", "follow_up", "closed", "declined", "archived"}:
        raise HTTPException(422, "Unsupported opportunity stage")
    if body.contact_id and not session.get(Contact, body.contact_id):
        raise HTTPException(422, "Linked contact was not found")
    if body.project_id and not session.get(Project, body.project_id):
        raise HTTPException(422, "Linked project was not found")
    return tools.create_opportunity(session, body)


@app.post("/api/opportunities/extract", dependencies=[Depends(require_auth)])
async def extract_opportunity(body: OpportunityExtractRequest, session: Session = Depends(session_dep)):
    try:
        return await opportunity_service.extract_opportunity(session, body.source_url, body.source_text)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        log.warning("Opportunity extraction failed (%s)", type(exc).__name__)
        raise HTTPException(502, "Could not extract opportunity details. Check that an AI model is available, or add the opportunity manually.") from exc


@app.patch("/api/opportunities/{opportunity_id}", response_model=Opportunity, dependencies=[Depends(require_auth)])
def edit_opportunity(opportunity_id: int, changes: dict, session: Session = Depends(session_dep)):
    if "pipeline_stage" in changes and changes["pipeline_stage"] not in {"new", "interested", "drafting", "applied", "follow_up", "closed", "declined", "archived"}:
        raise HTTPException(422, "Unsupported opportunity stage")
    if changes.get("contact_id") and not session.get(Contact, changes["contact_id"]):
        raise HTTPException(422, "Linked contact was not found")
    if changes.get("project_id") and not session.get(Project, changes["project_id"]):
        raise HTTPException(422, "Linked project was not found")
    try:
        opportunity = tools.update_opportunity(session, opportunity_id, changes)
    except ValueError as exc:
        raise HTTPException(422, "Opportunity dates must use YYYY-MM-DD format") from exc
    if opportunity is None:
        raise HTTPException(404, "Opportunity not found")
    return opportunity


@app.delete("/api/opportunities/{opportunity_id}", status_code=204, dependencies=[Depends(require_auth)])
def remove_opportunity(opportunity_id: int, session: Session = Depends(session_dep)):
    if not tools.delete_opportunity(session, opportunity_id):
        raise HTTPException(404, "Opportunity not found")


@app.post("/api/opportunities/{opportunity_id}/draft", response_model=Opportunity, dependencies=[Depends(require_auth)])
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


@app.get("/api/profile", response_model=UserProfile, dependencies=[Depends(require_auth)])
def get_profile(session: Session = Depends(session_dep)):
    profile = session.get(UserProfile, 1)
    if profile is None:
        profile = UserProfile()
        session.add(profile)
        session.commit()
        session.refresh(profile)
    return profile


@app.patch("/api/profile", response_model=UserProfile, dependencies=[Depends(require_auth)])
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


@app.get("/api/calendar/status", dependencies=[Depends(require_auth)])
def calendar_status(session: Session = Depends(session_dep)):
    last_sync = session.exec(select(CalendarEvent).order_by(CalendarEvent.synced_at.desc())).first()
    calendar_config = calendar_service.configuration()
    return {"configured": calendar_service.configured(), "calendar_name": calendar_config["write_calendar_name"],
            "read_calendar_names": calendar_config["read_calendar_names"],
            "write_calendar_name": calendar_config["write_calendar_name"],
            "timezone": calendar_service.working_hours()["timezone"], "working_hours": calendar_service.working_hours(),
            "last_synced_at": last_sync.synced_at if last_sync else None}


@app.get("/api/calendar/events", response_model=list[CalendarEvent], dependencies=[Depends(require_auth)])
def calendar_events(start: datetime | None = None, end: datetime | None = None, session: Session = Depends(session_dep)):
    now = datetime.now().astimezone()
    start = start or now.replace(hour=0, minute=0, second=0, microsecond=0)
    end = end or start + timedelta(days=35)
    if end <= start:
        raise HTTPException(422, "Calendar end must be after start")
    return list(session.exec(select(CalendarEvent).where(CalendarEvent.start_at < end, CalendarEvent.end_at >= start).order_by(CalendarEvent.start_at)).all())


@app.post("/api/calendar/sync", dependencies=[Depends(require_auth)])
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


@app.get("/api/calendar/availability", dependencies=[Depends(require_auth)])
def get_calendar_availability(start: datetime, end: datetime):
    if end <= start:
        raise HTTPException(422, "Calendar end must be after start")
    return calendar_service.availability(start, end)


@app.get("/api/calendar/blocks", response_model=list[ProposedBlock], dependencies=[Depends(require_auth)])
def calendar_blocks(session: Session = Depends(session_dep)):
    return list(session.exec(select(ProposedBlock).order_by(ProposedBlock.start_at)).all())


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


async def _resolve_chat_calendar_action(session: Session, message, approved: bool):
    """Resolve an approval card created by a team or private crew chat."""
    try:
        action = json.loads(message.approval_action or "{}")
    except json.JSONDecodeError:
        return None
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


@app.post("/api/calendar/blocks", response_model=ProposedBlock, status_code=201, dependencies=[Depends(require_auth)])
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


@app.post("/api/calendar/blocks/{block_id}/resolve", response_model=ProposedBlock, dependencies=[Depends(require_auth)])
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


@app.delete("/api/projects/{project_id}", status_code=204, dependencies=[Depends(require_auth)])
def remove_project(project_id: int, session: Session = Depends(session_dep)):
    if session.exec(select(ReceivedIncome).where(ReceivedIncome.project_id == project_id)).first():
        raise HTTPException(409, "This project has received-payment records. Remove those records first if you really want to delete the project.")
    if not tools.delete_project(session, project_id):
        raise HTTPException(404, "Project not found")


@app.get("/api/crew", response_model=list[CrewMember], dependencies=[Depends(require_auth)])
def crew(session: Session = Depends(session_dep)):
    return tools.list_crew(session)


@app.get("/api/memories", response_model=list[Memory], dependencies=[Depends(require_auth)])
def memories(session: Session = Depends(session_dep)):
    return list(session.exec(select(Memory).order_by(Memory.importance.desc(), Memory.updated_at.desc())).all())


@app.post("/api/crew", response_model=CrewMember, status_code=201, dependencies=[Depends(require_auth)])
def add_crew_member(member: CrewMember, session: Session = Depends(session_dep)):
    member.id = None
    return tools.create_crew_member(session, member)


@app.get("/api/crew/{member_id}", response_model=CrewMember, dependencies=[Depends(require_auth)])
def crew_detail(member_id: int, session: Session = Depends(session_dep)):
    member = tools.get_crew_member(session, member_id)
    if member is None:
        raise HTTPException(404, "Crew member not found")
    return member


@app.patch("/api/crew/{member_id}", response_model=CrewMember, dependencies=[Depends(require_auth)])
def edit_crew_member(member_id: int, changes: dict, session: Session = Depends(session_dep)):
    member = tools.update_crew_member(session, member_id, changes)
    if member is None:
        raise HTTPException(404, "Crew member not found")
    return member


@app.delete("/api/crew/{member_id}", status_code=204, dependencies=[Depends(require_auth)])
def remove_crew_member(member_id: int, session: Session = Depends(session_dep)):
    if not tools.delete_crew_member(session, member_id):
        raise HTTPException(404, "Crew member not found")


@app.get("/api/models/status", dependencies=[Depends(require_auth)])
def models_status(session: Session = Depends(session_dep)):
    return {**ai.provider_status(), "claude_usage": deep_reasoning.usage_status(session)}


@app.get("/api/chat/members/{member_id}", dependencies=[Depends(require_auth)])
def get_member_chat(member_id: int, session: Session = Depends(session_dep)):
    member = tools.get_crew_member(session, member_id)
    if member is None:
        raise HTTPException(404, "Crew member not found")
    thread = crew_chat.thread_for_member(session, member)
    return {"thread_id": thread.id, "messages": crew_chat.get_messages(session, thread.id or 0)}


@app.post("/api/chat/members/{member_id}", dependencies=[Depends(require_auth)])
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


@app.post("/api/chat/approvals/{message_id}", dependencies=[Depends(require_auth)])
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


@app.get("/api/team-chat", response_model=list[TeamChatMessage], dependencies=[Depends(require_auth)])
def get_team_chat(session: Session = Depends(session_dep)):
    return team_chat.get_messages(session)


@app.post("/api/team-chat", response_model=list[TeamChatMessage], dependencies=[Depends(require_auth)])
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


@app.post("/api/team-chat/approvals/{message_id}", dependencies=[Depends(require_auth)])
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


@app.get("/api/meetings", response_model=list[Meeting], dependencies=[Depends(require_auth)])
def get_meetings(session: Session = Depends(session_dep)):
    return meetings.list_meetings(session)


@app.post("/api/meetings", response_model=Meeting, status_code=201, dependencies=[Depends(require_auth)])
def add_meeting(body: MeetingCreateRequest, session: Session = Depends(session_dep)):
    if not body.title.strip():
        raise HTTPException(422, "Meeting title is required")
    try:
        return meetings.create_meeting(session, body.title, body.scheduled_at, body.recurrence, body.attendee_ids)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/meetings/{meeting_id}/run", response_model=Meeting, dependencies=[Depends(require_auth)])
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


@app.delete("/api/meetings/{meeting_id}", status_code=204, dependencies=[Depends(require_auth)])
def cancel_meeting(meeting_id: int, session: Session = Depends(session_dep)):
    meeting = session.get(Meeting, meeting_id)
    if meeting is None:
        raise HTTPException(404, "Meeting not found")
    session.delete(meeting)
    session.commit()


@app.get("/api/nudges", response_model=list[Nudge], dependencies=[Depends(require_auth)])
def get_nudges(session: Session = Depends(session_dep)):
    return list(session.exec(select(Nudge).order_by(Nudge.created_at.desc())).all())


@app.get("/api/daily-briefings", dependencies=[Depends(require_auth)])
def get_daily_briefings(limit: int = 60, session: Session = Depends(session_dep)):
    rows = session.exec(select(DailyBriefing).order_by(DailyBriefing.date_key.desc()).limit(max(1, min(limit, 180)))).all()
    return [daily_briefings.briefing_json(row) for row in rows]


@app.get("/api/daily-briefings/today", dependencies=[Depends(require_auth)])
async def get_today_briefing(session: Session = Depends(session_dep)):
    row = await daily_briefings.create_daily_briefing(session)
    return daily_briefings.briefing_json(row)


@app.post("/api/daily-briefings/today/refresh", dependencies=[Depends(require_auth)])
async def refresh_today_briefing(session: Session = Depends(session_dep)):
    row = await daily_briefings.create_daily_briefing(session, force=True)
    return daily_briefings.briefing_json(row)


@app.get("/api/activity", dependencies=[Depends(require_auth)])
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


@app.patch("/api/nudges/{nudge_id}", response_model=Nudge, dependencies=[Depends(require_auth)])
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


@app.get("/api/notifications/status", dependencies=[Depends(require_auth)])
def get_notification_status(session: Session = Depends(session_dep)):
    public_key = notifications.public_vapid_key(session)
    return {**notifications.push_status(session), "public_key": public_key}


@app.patch("/api/notifications/settings", dependencies=[Depends(require_auth)])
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


@app.post("/api/notifications/subscribe", dependencies=[Depends(require_auth)])
def subscribe_push(body: PushSubscriptionRequest, session: Session = Depends(session_dep)):
    try:
        notifications.save_subscription(session, body.subscription)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return notifications.push_status(session)


@app.post("/api/notifications/presence", dependencies=[Depends(require_auth)])
def notification_presence(body: DevicePresenceRequest, session: Session = Depends(session_dep)):
    return {"ok": notifications.set_device_active(session, body.endpoint, body.active)}


@app.delete("/api/notifications/subscribe", dependencies=[Depends(require_auth)])
def unsubscribe_push(body: PushSubscriptionRequest, session: Session = Depends(session_dep)):
    endpoint = body.subscription.get("endpoint", "")
    notifications.remove_subscription(session, endpoint)
    return notifications.push_status(session)


@app.post("/api/notifications/test", dependencies=[Depends(require_auth)])
async def test_push(session: Session = Depends(session_dep)):
    nudge = Nudge(title="Starship push test", message="Push notifications are connected to this device.", kind="test")
    session.add(nudge)
    session.commit()
    session.refresh(nudge)
    report = await notifications.deliver_nudge_report(nudge.id or 0, force=True)
    report["devices"] = notifications.push_status(session)["devices"]
    report["nudge_id"] = nudge.id
    return report


static_dir = Path(__file__).resolve().parents[2] / "frontend" / "dist"
@app.get("/")
def root():
    index = static_dir / "index.html"
    if index.exists():
        return FileResponse(index)
    return HTMLResponse("""
        <main style="font:16px system-ui;max-width:620px;margin:12vh auto;padding:24px;color:#26332b">
          <h1>Flammington Ship is running</h1>
          <p>The web app has not been built yet. In a second Terminal window, run:</p>
          <pre>cd "frontend" &amp;&amp; npm install &amp;&amp; npm run build</pre>
          <p>Then restart the backend and reload this page.</p>
        </main>
    """)

if static_dir.exists():
    app.mount("/assets", StaticFiles(directory=static_dir / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        root = static_dir.resolve()
        target = (root / path).resolve()
        # Only serve files inside the built frontend; "../" segments must never
        # reach backend/.env, the database, or other project files.
        if path and target.is_relative_to(root) and target.is_file():
            return FileResponse(target)
        return FileResponse(root / "index.html")
