"""Opportunities as quick cards to decide on, a brief with everything about one, and activating it as a mission."""
import json
import re
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlmodel import Session, select

from . import applications, crew_life, notifications, tools, workback
from .models import MissionStep, Opportunity, Project, ProjectTask

SHORT = 220
DECISIONS = {"interested", "not_interested", "not_now"}
EVENT_TYPES = re.compile(r"event|jam|festival|conference|showcase|screening|networking|workshop", re.I)
EVENT_STEPS = ["Register or RSVP", "Plan getting there", "Prepare what to bring"]
DECK_SOON_DAYS = 14


def _short(text: str, limit: int = SHORT) -> str:
    """The first sentence or two, cut cleanly."""
    text = " ".join((text or "").split())
    if len(text) <= limit:
        return text
    sentences = re.split(r"(?<=[.!?])\s+", text)
    kept = ""
    for sentence in sentences:
        if len(kept) + len(sentence) + 1 > limit:
            break
        kept = f"{kept} {sentence}".strip()
    return kept or text[:limit - 1].rsplit(" ", 1)[0] + "…"


def _label(kind: str) -> str:
    return (kind or "other").replace("_", " ").strip().capitalize()


def is_event(item: Opportunity) -> bool:
    return bool(item.event_date or item.event_start_at) and bool(EVENT_TYPES.search(item.opportunity_type or "") or not item.deadline)


def _dates(item: Opportunity, today: date) -> list[dict]:
    found = []
    if item.deadline:
        found.append({"label": "Closes", "date": item.deadline.isoformat(), "days": (item.deadline - today).days})
    start = item.event_start_at.date() if item.event_start_at else item.event_date
    if start:
        end = item.event_end_at.date() if item.event_end_at else None
        found.append({"label": "Happens", "date": start.isoformat(), "until": end.isoformat() if end and end != start else None, "days": (start - today).days})
    if item.revisit_on:
        found.append({"label": "Look again", "date": item.revisit_on.isoformat(), "days": (item.revisit_on - today).days})
    return found


def _pack(item: Opportunity) -> dict | None:
    try:
        return json.loads(item.application_pack) if item.application_pack else None
    except ValueError:
        return None


def card(item: Opportunity, check: dict | None, today: date) -> dict:
    return {
        "id": item.id, "title": item.title, "organisation": item.organisation, "type": _label(item.opportunity_type),
        "stage": item.pipeline_stage, "recommended_by": item.recommended_by,
        "fit": item.opportunity_fit_score, "priority": item.action_priority_score or None, "confidence": item.confidence,
        "what": _short(item.description), "why": _short(item.fit_rationale or item.recommended_next_action),
        "dates": _dates(item, today), "where": ", ".join(part for part in (item.geographic_scope, "remote" if item.remote_eligibility == "yes" else "") if part),
        "money": item.compensation, "time": check, "source_url": item.source_url,
        "has_pack": bool(item.application_pack), "project_id": item.project_id, "task_id": item.task_id,
    }


def _ordered(rows: list[Opportunity], today: date) -> list[Opportunity]:
    """Anything closing soon first, then the best fits."""
    def key(item: Opportunity):
        soon = item.deadline is not None and 0 <= (item.deadline - today).days <= DECK_SOON_DAYS
        return (0 if soon else 1, item.deadline or date.max if soon else date.max, -(item.opportunity_fit_score or item.fit_score or 0), item.id)
    return sorted(rows, key=key)


def cards(session: Session, stage: str) -> list[dict]:
    today = crew_life.local_today(session)
    checks = applications.time_checks(session, datetime.now(timezone.utc), today)
    rows = session.exec(select(Opportunity).where(Opportunity.pipeline_stage == stage)).all()
    return [card(item, checks.get(item.id), today) for item in _ordered(list(rows), today)]


def brief(session: Session, item: Opportunity) -> dict:
    """Everything about one opportunity: what, why, when, where, what it asks for and what to do."""
    today = crew_life.local_today(session)
    check = applications.time_checks(session, datetime.now(timezone.utc), today).get(item.id)
    pack = _pack(item)
    quest = session.get(Project, item.project_id) if item.project_id else None
    mission = session.get(ProjectTask, item.task_id) if item.task_id else None
    if pack:
        to_do = [{"title": row["title"], "status": row["status"], "note": row.get("note", "")} for row in pack.get("items", []) if row.get("status") != "ready"]
        requirements = pack.get("check_first", [])
    else:
        to_do = [{"title": title, "status": "needs_you", "note": ""} for title in (EVENT_STEPS if is_event(item) else [step for step, _ in workback.DEFAULT_STEPS])]
        requirements = []
    return {
        **card(item, check, today),
        "description": item.description, "why_full": item.fit_rationale, "next_action": item.recommended_next_action,
        "eligibility": item.eligibility_status, "expenses": item.estimated_expenses, "effort_hours": item.estimated_effort_hours,
        "how_to_apply": pack.get("how_to_apply", "") if pack else "", "summary": pack.get("summary", "") if pack else "",
        "requirements": requirements, "to_do": to_do, "to_do_is_guess": not pack, "notes": item.notes,
        "quest": {"id": quest.id, "title": quest.title} if quest else None,
        "mission": {"id": mission.id, "title": mission.title, "status": mission.status} if mission else None,
        "is_event": is_event(item), "application_pack": item.application_pack, "pipeline_stage": item.pipeline_stage,
    }


def decide(session: Session, item: Opportunity, decision: str, revisit_on: date | None = None, reason: str = "") -> Opportunity:
    if decision not in DECISIONS:
        raise ValueError("Choose interested, not interested or not right now.")
    if decision == "not_now":
        return applications.not_this_time(session, item, reason, revisit_on)
    # Each decision also teaches the scoring what's worth recommending.
    if decision == "interested":
        item.pipeline_stage, item.recommendation_feedback = "interested", "useful"
    else:
        item.pipeline_stage, item.closed_reason, item.recommendation_feedback = "declined", "not_interested", "not_useful"
    item.updated_at = datetime.now(timezone.utc)
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


def activate(session: Session, item: Opportunity, quest_id: int | None) -> dict:
    """Turn the opportunity into a mission, in a quest Marcus chose or a new side quest of its own."""
    if item.task_id and session.get(ProjectTask, item.task_id):
        raise ValueError("This opportunity already has a mission.")
    if quest_id is not None:
        quest = session.get(Project, quest_id)
        if quest is None:
            raise ValueError("That quest no longer exists.")
    else:
        quest = tools.create_project(session, Project(title=item.title[:160], description=_short(item.description, 400), status="active", quest_type="side",
                                                      quest_active=True, priority="medium", deadline=item.deadline, category="Opportunity"))
    event = is_event(item)
    pack = _pack(item)
    start = item.event_start_at.date() if item.event_start_at else item.event_date
    task = ProjectTask(
        title=(f"Attend: {item.title}" if event else f"Apply: {item.title}")[:240],
        description=_short(item.fit_rationale or item.description, 400),
        kind="fixed" if event else "work",
        due_date=start if event else (item.deadline - timedelta(days=1) if item.deadline else None),
        start_time=item.event_start_at.replace(tzinfo=item.event_start_at.tzinfo or timezone.utc).astimezone(ZoneInfo(notifications.settings_for(session).timezone)).strftime("%H:%M") if event and item.event_start_at else "",
        estimate_minutes=round(item.estimated_effort_hours * 60) if item.estimated_effort_hours and not event else None)
    task = tools.create_project_task(session, quest.id, task, source="user")
    titles = [row["title"] for row in pack.get("items", [])] if pack and not event else EVENT_STEPS if event else [step for step, _ in workback.DEFAULT_STEPS]
    for position, title in enumerate(titles[:12], start=1):
        session.add(MissionStep(task_id=task.id, title=title[:240], position=position))
    item.project_id, item.task_id = quest.id, task.id
    if item.pipeline_stage in {"new", "interested"}:
        item.pipeline_stage = "drafting"
    item.updated_at = datetime.now(timezone.utc)
    session.add(item)
    session.commit()
    return {"quest_id": quest.id, "mission_id": task.id, "created_quest": quest_id is None}
