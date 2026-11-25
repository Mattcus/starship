"""Schedule settings, opportunity decisions and results, credits, and the path to leaving the day job."""
import json
import logging
import re
from datetime import date, datetime, time, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from .. import applications, checklist, crew_life, opportunity_cards, path, schedule
from ..models import CalendarRole, Credit, EventRule, FinancialProfile, Opportunity, PastIncome, Project, ScheduleSettings
from .common import require_auth, session_dep

log = logging.getLogger(__name__)
router = APIRouter(dependencies=[Depends(require_auth)])


def _opportunity(session: Session, opportunity_id: int) -> Opportunity:
    item = session.get(Opportunity, opportunity_id)
    if item is None:
        raise HTTPException(404, "Opportunity not found")
    return item


# ---- Schedule ----
class ScheduleRequest(BaseModel):
    weekday_start: str
    weekday_end: str
    weekends: bool
    weekend_start: str
    weekend_end: str
    daily_focus_minutes: int = Field(ge=30, le=720)
    focus_period_minutes: int = Field(ge=0, le=720)


class CalendarRoleRequest(BaseModel):
    role: str
    project_id: int | None = None


class EventRuleRequest(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    important: bool = False
    project_id: int | None = None


@router.get("/api/schedule/settings")
def schedule_settings(session: Session = Depends(session_dep)):
    return schedule.settings_for(session).model_dump()


@router.put("/api/schedule/settings")
def save_schedule_settings(body: ScheduleRequest, session: Session = Depends(session_dep)):
    try:
        for start, end in ((body.weekday_start, body.weekday_end), (body.weekend_start, body.weekend_end)):
            if time.fromisoformat(start) >= time.fromisoformat(end):
                raise HTTPException(422, "The finish time needs to be after the start time.")
    except ValueError as exc:
        raise HTTPException(422, "Times must look like 09:00.") from exc
    row = session.get(ScheduleSettings, 1) or ScheduleSettings(id=1)
    for key, value in body.model_dump().items():
        setattr(row, key, value)
    session.add(row)
    session.commit()
    session.refresh(row)
    return row.model_dump()


class CalendarSourcesRequest(BaseModel):
    reading: list[str]


@router.get("/api/schedule/calendar-sources")
async def calendar_sources(session: Session = Depends(session_dep)):
    """Every calendar on the iCloud account and which ones Starship reads."""
    import asyncio
    import json
    from .. import calendar_service
    try:
        found = await asyncio.to_thread(calendar_service.available_calendars)
    except RuntimeError as exc:
        raise HTTPException(502, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(502, f"Couldn't reach iCloud Calendar ({type(exc).__name__}). Try again in a moment.") from exc
    chosen = calendar_service.chosen_read_setting(session)
    setting = chosen if chosen is not None else calendar_service.configuration()["read_calendar_names"]
    reading = found["names"] if setting.strip() == "*" else [name for name in found["names"]
                                                             if name.casefold() in {part.strip().casefold() for part in setting.split(",")}]
    return {"calendars": [{"name": name, "reading": name in reading or name == found["write"], "is_starship": name == found["write"]} for name in found["names"]],
            "write": found["write"]}


@router.put("/api/schedule/calendar-sources")
async def save_calendar_sources(body: CalendarSourcesRequest, session: Session = Depends(session_dep)):
    """Choose which calendars to read, then sync straight away so the change shows."""
    import json
    from .. import calendar_service
    names = [name.strip() for name in body.reading if name.strip()]
    if not names:
        raise HTTPException(422, "Choose at least one calendar to read.")
    row = session.get(ScheduleSettings, 1) or ScheduleSettings(id=1)
    row.read_calendars = json.dumps(names)
    session.add(row)
    session.commit()
    try:
        result = await calendar_service.sync_cached_calendar(session)
    except Exception as exc:
        session.rollback()
        raise HTTPException(502, f"Saved, but the sync didn't finish: {exc if isinstance(exc, RuntimeError) else type(exc).__name__}. It'll try again on the next sync.") from exc
    return {"ok": True, "events": result.get("events"), "calendars": schedule.calendars(session)}


@router.get("/api/schedule/calendars")
def schedule_calendars(session: Session = Depends(session_dep)):
    return schedule.calendars(session)


@router.put("/api/schedule/calendars/{calendar_name}")
def save_calendar_role(calendar_name: str, body: CalendarRoleRequest, session: Session = Depends(session_dep)):
    if body.role not in schedule.ROLES:
        raise HTTPException(422, "Unknown calendar role")
    if body.project_id and not session.get(Project, body.project_id):
        raise HTTPException(422, "Linked project was not found")
    row = session.get(CalendarRole, calendar_name) or CalendarRole(calendar_name=calendar_name)
    row.role, row.project_id = body.role, body.project_id
    session.add(row)
    session.commit()
    return schedule.calendars(session)


@router.get("/api/schedule/event-rules")
def event_rules(session: Session = Depends(session_dep)):
    return session.exec(select(EventRule).order_by(EventRule.title)).all()


@router.post("/api/schedule/event-rules")
def save_event_rule(body: EventRuleRequest, session: Session = Depends(session_dep)):
    if body.project_id and not session.get(Project, body.project_id):
        raise HTTPException(422, "Linked project was not found")
    key = schedule.rule_key(body.title)
    row = session.exec(select(EventRule).where(EventRule.title_key == key)).first()
    if not body.important and not body.project_id:
        if row:
            session.delete(row)
            session.commit()
        return {"title": body.title, "important": False, "project_id": None}
    row = row or EventRule(title_key=key)
    row.title, row.important, row.project_id = body.title, body.important, body.project_id
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


# ---- Opportunities ----
class NotThisTimeRequest(BaseModel):
    reason: str = Field(default="", max_length=300)
    revisit_on: date | None = None


class OutcomeRequest(BaseModel):
    outcome: str
    note: str = Field(default="", max_length=600)
    value: float | None = Field(default=None, ge=0)


class MergeRequest(BaseModel):
    other_id: int


class DecideRequest(BaseModel):
    decision: str
    revisit_on: date | None = None
    reason: str = Field(default="", max_length=300)


class ActivateRequest(BaseModel):
    quest_id: int | None = None


@router.get("/api/opportunities/deck")
def opportunity_deck(session: Session = Depends(session_dep)):
    """New opportunities as quick cards to decide on."""
    return opportunity_cards.cards(session, "new")


@router.get("/api/opportunities/interested")
def opportunities_interested(session: Session = Depends(session_dep)):
    return opportunity_cards.cards(session, "interested")


@router.get("/api/opportunities/{opportunity_id}/brief")
def opportunity_brief(opportunity_id: int, session: Session = Depends(session_dep)):
    return opportunity_cards.brief(session, _opportunity(session, opportunity_id))


@router.post("/api/opportunities/{opportunity_id}/decide")
def decide_opportunity(opportunity_id: int, body: DecideRequest, session: Session = Depends(session_dep)):
    try:
        item = opportunity_cards.decide(session, _opportunity(session, opportunity_id), body.decision, body.revisit_on, body.reason)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"id": item.id, "stage": item.pipeline_stage}


@router.post("/api/opportunities/{opportunity_id}/activate")
def activate_opportunity(opportunity_id: int, body: ActivateRequest, session: Session = Depends(session_dep)):
    try:
        return opportunity_cards.activate(session, _opportunity(session, opportunity_id), body.quest_id)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/api/projects/{quest_id}/opportunities")
def quest_opportunities(quest_id: int, session: Session = Depends(session_dep)):
    """Opportunities linked to a quest, so its missions can open their brief."""
    rows = session.exec(select(Opportunity).where(Opportunity.project_id == quest_id)).all()
    return [{"id": row.id, "title": row.title, "task_id": row.task_id, "stage": row.pipeline_stage} for row in rows]


@router.get("/api/opportunities/time-checks")
def opportunity_time_checks(session: Session = Depends(session_dep)):
    return applications.time_checks(session, datetime.now(timezone.utc), crew_life.local_today(session))


@router.get("/api/opportunities/results")
def opportunity_results(session: Session = Depends(session_dep)):
    return applications.results(session)


@router.post("/api/opportunities/{opportunity_id}/not-this-time", response_model=Opportunity)
def opportunity_not_this_time(opportunity_id: int, body: NotThisTimeRequest, session: Session = Depends(session_dep)):
    return applications.not_this_time(session, _opportunity(session, opportunity_id), body.reason, body.revisit_on)


@router.post("/api/opportunities/{opportunity_id}/outcome", response_model=Opportunity)
def opportunity_outcome(opportunity_id: int, body: OutcomeRequest, session: Session = Depends(session_dep)):
    try:
        return applications.record_outcome(session, _opportunity(session, opportunity_id), body.outcome, crew_life.local_today(session), body.note,
                                           round(body.value * 100) if body.value else None)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/api/opportunities/{opportunity_id}/reopen", response_model=Opportunity)
def opportunity_reopen(opportunity_id: int, session: Session = Depends(session_dep)):
    return applications.reopen(session, _opportunity(session, opportunity_id))


@router.post("/api/opportunities/{opportunity_id}/merge", response_model=Opportunity)
def opportunity_merge(opportunity_id: int, body: MergeRequest, session: Session = Depends(session_dep)):
    if body.other_id == opportunity_id:
        raise HTTPException(422, "Choose a different opportunity to merge.")
    return applications.merge(session, _opportunity(session, opportunity_id), _opportunity(session, body.other_id))


@router.post("/api/opportunities/{opportunity_id}/pack")
async def opportunity_pack(opportunity_id: int, session: Session = Depends(session_dep)):
    try:
        await applications.build_pack(session, _opportunity(session, opportunity_id))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:
        log.warning("Application pack failed (%s)", type(exc).__name__)
        raise HTTPException(502, "The crew couldn't build this right now. Check that a model is available and try again.") from exc
    return _opportunity(session, opportunity_id)


# ---- Credits ----
class CreditRequest(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    role: str = Field(default="", max_length=200)
    kind: str = Field(default="other", max_length=30)
    organisation: str = Field(default="", max_length=200)
    year: int | None = Field(default=None, ge=1950, le=2100)
    link: str = Field(default="", max_length=500)
    notes: str = Field(default="", max_length=2000)
    paid: float | None = Field(default=None, ge=0)
    use_in_pitches: bool = True
    project_id: int | None = None


class CreditImportRequest(BaseModel):
    text: str = Field(min_length=3, max_length=12000)


def _apply_credit(row: Credit, body: CreditRequest) -> Credit:
    data = body.model_dump(exclude={"paid"})
    for key, value in data.items():
        setattr(row, key, value)
    row.paid_cents = round(body.paid * 100) if body.paid is not None else None
    row.updated_at = datetime.now(timezone.utc)
    return row


@router.get("/api/credits")
def list_credits(session: Session = Depends(session_dep)):
    return session.exec(select(Credit).order_by(Credit.year.desc(), Credit.id.desc())).all()


@router.post("/api/credits", status_code=201)
def add_credit(body: CreditRequest, session: Session = Depends(session_dep)):
    row = _apply_credit(Credit(title=body.title), body)
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


@router.post("/api/credits/import")
async def import_credits(body: CreditImportRequest, session: Session = Depends(session_dep)):
    try:
        return await applications.import_credits(session, body.text)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        log.warning("Credit import failed (%s)", type(exc).__name__)
        raise HTTPException(502, "The crew couldn't read that list right now. Try again, or add them one at a time.") from exc


@router.patch("/api/credits/{credit_id}")
def edit_credit(credit_id: int, body: CreditRequest, session: Session = Depends(session_dep)):
    row = session.get(Credit, credit_id)
    if row is None:
        raise HTTPException(404, "Credit not found")
    session.add(_apply_credit(row, body))
    session.commit()
    session.refresh(row)
    return row


@router.delete("/api/credits/{credit_id}", status_code=204)
def delete_credit(credit_id: int, session: Session = Depends(session_dep)):
    row = session.get(Credit, credit_id)
    if row is None:
        raise HTTPException(404, "Credit not found")
    session.delete(row)
    session.commit()


# ---- What Starship still needs ----
@router.get("/api/checklist")
def checklist_summary(session: Session = Depends(session_dep)):
    return checklist.summary(session)


@router.post("/api/checklist/bring-back")
def checklist_bring_back(session: Session = Depends(session_dep)):
    return checklist.bring_back(session)


@router.post("/api/checklist/{key}/later")
def checklist_later(key: str, session: Session = Depends(session_dep)):
    return checklist.later(session, key)


@router.post("/api/checklist/{key}/not-needed")
def checklist_not_needed(key: str, session: Session = Depends(session_dep)):
    try:
        return checklist.not_needed(session, key)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


# ---- The path ----
class PathRequest(BaseModel):
    target: float | None = Field(default=None, ge=0)
    leave_by: date | None = None
    first_step_fraction: float | None = Field(default=None, ge=0, le=1)


class PastIncomeRequest(BaseModel):
    months: dict[str, float]


@router.get("/api/path")
def path_summary(session: Session = Depends(session_dep)):
    return path.summary(session)


@router.patch("/api/path")
def save_path(body: PathRequest, session: Session = Depends(session_dep)):
    profile = session.get(FinancialProfile, 1) or FinancialProfile()
    changes = body.model_dump(exclude_unset=True)
    today = crew_life.local_today(session)
    if "target" in changes:
        profile.replacement_income_target = body.target
    if "first_step_fraction" in changes:
        profile.desired_employment_fraction = body.first_step_fraction
    if "leave_by" in changes:
        if body.leave_by and body.leave_by <= today:
            raise HTTPException(422, "Choose a date in the future.")
        # Pace is measured from where he stands on the day he picks a date.
        if body.leave_by != profile.leave_by:
            profile.pace_start_on = today if body.leave_by else None
            profile.pace_start_cents = path.summary(session, today)["current_cents"] if body.leave_by else None
        profile.leave_by = body.leave_by
    profile.updated_at = datetime.now(timezone.utc)
    session.add(profile)
    session.commit()
    return path.summary(session, today)


@router.put("/api/path/past-income")
def save_past_income(body: PastIncomeRequest, session: Session = Depends(session_dep)):
    existing = {row.month: row for row in session.exec(select(PastIncome)).all()}
    for month, amount in body.months.items():
        if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month) or amount < 0:
            raise HTTPException(422, "Each month needs a date like 2026-03 and an amount of zero or more.")
        row = existing.get(month) or PastIncome(month=month)
        row.amount_cents = round(amount * 100)
        session.add(row)
    session.commit()
    return path.summary(session)
