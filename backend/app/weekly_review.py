"""The Friday reality check: what Marcus said mattered, set against what actually happened this week."""
import json
import logging
import re
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlmodel import Session, select

from . import chat_model, crew_life
from .models import (CalendarEvent, Commitment, CrewMember, FinancialProfile, Goal, Invoice, Opportunity, Project, ProjectTask,
                     ProposedBlock, ReceivedIncome, WeeklyReview)
from .opportunity_service import _json_object

log = logging.getLogger(__name__)

# Words that describe the medium rather than name the project, so "Bravado rehearsal" still counts towards "Bravado Score".
GENERIC_WORDS = {"score", "project", "film", "game", "album", "musical", "show", "the", "a", "an", "short", "feature"}
LONGEST_EVENT_HOURS = 16


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _title_keys(title: str) -> list[str]:
    title = title.casefold().strip()
    keys = {title, title.split(":")[0].strip()}
    words = [word for word in re.findall(r"[\w'’-]+", title.split(":")[0]) if word not in GENERIC_WORDS]
    if words:
        keys.add(" ".join(words))
    return sorted((key for key in keys if len(key) >= 4), key=len, reverse=True)


def _match_project(title: str, keys: list[tuple[str, int]]) -> int | None:
    text = title.casefold()
    return next((project_id for key, project_id in keys if re.search(rf"(?<!\w){re.escape(key)}(?!\w)", text)), None)


def _normal(title: str) -> str:
    return " ".join(re.findall(r"\w+", title.casefold()))


def week_key(day: date) -> str:
    return day.strftime("%G-W%V")


def facts(session: Session, end_day: date | None = None, now: datetime | None = None) -> dict:
    """Every number in the review comes from here, never from the model."""
    from .notifications import settings_for
    now = now or datetime.now(timezone.utc)
    zone = ZoneInfo(settings_for(session).timezone)
    end_day = end_day or now.astimezone(zone).date()
    start_day = end_day - timedelta(days=6)
    start = datetime.combine(start_day, time.min, zone).astimezone(timezone.utc)
    end = min(now, datetime.combine(end_day + timedelta(days=1), time.min, zone).astimezone(timezone.utc))

    projects = list(session.exec(select(Project)).all())
    keys = sorted(((key, project.id) for project in projects for key in _title_keys(project.title)), key=lambda pair: len(pair[0]), reverse=True)
    block_projects = {block.external_uid: block.project_id for block in session.exec(select(ProposedBlock).where(
        ProposedBlock.status == "approved", ProposedBlock.external_uid != "")).all() if block.project_id}

    hours: dict[int, float] = {}
    other_hours = 0.0
    events = session.exec(select(CalendarEvent).where(CalendarEvent.start_at < end, CalendarEvent.end_at > start,
                                                      CalendarEvent.all_day.is_(False))).all()
    for event in events:
        length = (min(_aware(event.end_at), end) - max(_aware(event.start_at), start)).total_seconds() / 3600
        if length <= 0 or length > LONGEST_EVENT_HOURS:
            continue
        project_id = block_projects.get(event.uid) or _match_project(event.title, keys)
        if project_id:
            hours[project_id] = hours.get(project_id, 0) + length
        else:
            other_hours += length

    active = [project for project in projects if project.status in {"active", "blocked"}]
    rows = [{"id": project.id, "title": project.title, "priority": project.priority, "goal_id": project.goal_id,
             "deadline": project.deadline.isoformat() if project.deadline else None, "hours": round(hours.get(project.id, 0), 1)} for project in active]
    rows.sort(key=lambda row: -row["hours"])
    for project in projects:
        if project.status not in {"active", "blocked"} and hours.get(project.id):
            rows.append({"id": project.id, "title": project.title, "priority": project.priority, "goal_id": project.goal_id,
                         "deadline": project.deadline.isoformat() if project.deadline else None, "hours": round(hours[project.id], 1)})

    goals = []
    for goal in session.exec(select(Goal).where(Goal.status == "active")).all():
        linked = [row for row in rows if row["goal_id"] == goal.id]
        goals.append({"title": goal.title, "why": goal.why, "hours": round(sum(row["hours"] for row in linked), 1),
                      "projects": [row["title"] for row in linked]})

    commitments = list(session.exec(select(Commitment).where(Commitment.for_date >= start_day, Commitment.for_date <= end_day)).all())
    kept = [item for item in commitments if item.status == "done"]
    let_go = [item for item in commitments if item.status in {"missed", "dropped"}]
    still_open = [item for item in commitments if item.status == "open"]
    repeats: dict[str, list[Commitment]] = {}
    for item in let_go + [item for item in still_open if item.for_date < end_day]:
        repeats.setdefault(_normal(item.title), []).append(item)
    repeated = [items[0].title for items in repeats.values() if len(items) >= 2]

    done_tasks = [task for task in session.exec(select(ProjectTask).where(ProjectTask.status == "done")).all()
                  if start <= _aware(task.updated_at) <= end]

    received = sum(item.amount_cents for item in session.exec(select(ReceivedIncome).where(
        ReceivedIncome.received_on >= start_day, ReceivedIncome.received_on <= end_day)).all())
    month = sum(item.amount_cents for item in session.exec(select(ReceivedIncome).where(
        ReceivedIncome.received_on >= end_day.replace(day=1), ReceivedIncome.received_on <= end_day)).all())
    profile = session.get(FinancialProfile, 1)
    overdue = session.exec(select(Invoice).where(Invoice.status == "sent", Invoice.due_on < end_day)).all()

    closing = sorted((item for item in session.exec(select(Opportunity).where(
        Opportunity.deadline >= end_day, Opportunity.deadline <= end_day + timedelta(days=14),
        Opportunity.pipeline_stage.in_(["interested", "drafting"]))).all()), key=lambda item: item.deadline)

    next_week = session.exec(select(CalendarEvent).where(CalendarEvent.start_at >= end, CalendarEvent.start_at < end + timedelta(days=7),
                                                         CalendarEvent.all_day.is_(False)).order_by(CalendarEvent.start_at)).all()
    booked: dict[str, int] = {}
    for event in next_week:
        project_id = block_projects.get(event.uid) or _match_project(event.title, keys)
        title = next((project.title for project in projects if project.id == project_id), None)
        if title:
            booked[title] = booked.get(title, 0) + 1

    neglected = [row["title"] for row in rows if row["priority"] == "high" and row["hours"] < 1
                 and row["id"] not in {task.project_id for task in done_tasks}]
    return {
        "from": start_day.isoformat(), "to": end_day.isoformat(),
        "projects": rows, "other_hours": round(other_hours, 1), "goals": goals,
        "commitments": {"kept": len(kept), "let_go": len(let_go), "open": len(still_open),
                        "kept_titles": [item.title for item in kept][:8], "let_go_titles": [item.title for item in let_go][:8]},
        "repeated": repeated[:5], "tasks_done": len(done_tasks), "neglected": neglected[:5],
        "money": {"received_cents": received, "month_cents": month,
                  "target_cents": round(profile.replacement_income_target * 100) if profile and profile.replacement_income_target else None,
                  "overdue_cents": sum(item.amount_cents for item in overdue), "overdue_count": len(overdue)},
        "booked_next_week": booked,
        "closing": [{"title": item.title, "deadline": item.deadline.isoformat()} for item in closing][:5],
    }


def default_decision(data: dict) -> str:
    if data["neglected"]:
        return f"{data['neglected'][0]} is high priority but got under an hour this week. Protect time for it next week, or pause it?"
    if data["repeated"]:
        return f"\"{data['repeated'][0]}\" has slipped more than once. Give it a real slot next week, or let it go for good?"
    if data["closing"]:
        return f"{data['closing'][0]['title']} closes {data['closing'][0]['deadline']}. Is it still worth applying? If so, block the time now."
    return "Nothing is pulling against your priorities this week. What's the one thing you most want finished by next Friday?"


def default_note(data: dict) -> str:
    kept, let_go = data["commitments"]["kept"], data["commitments"]["let_go"]
    busiest = next((row for row in data["projects"] if row["hours"]), None)
    time_line = f"{busiest['title']} got the most scheduled time at {busiest['hours']} hours." if busiest else "No scheduled time matched a project this week."
    return f"{time_line} You kept {kept} commitment{'' if kept == 1 else 's'} and let go of {let_go}."


def _author(session: Session) -> CrewMember | None:
    members = list(session.exec(select(CrewMember).where(CrewMember.active.is_(True)).order_by(CrewMember.id)).all())
    return next((member for member in members if member.name == "Eleanor"), members[0] if members else None)


async def generate(session: Session, *, end_day: date | None = None) -> WeeklyReview:
    """Build this week's review, replacing any earlier one so a re-run reflects the latest records."""
    end_day = end_day or crew_life.local_today(session)
    data = facts(session, end_day)
    note, decision = default_note(data), default_decision(data)
    author = _author(session)
    model_name = ""
    if author is not None:
        session.commit()
        system = (f"You are {author.name} on Marcus's crew, writing his weekly reality check. Using ONLY the facts below, write an honest, warm note "
                  "of two to four sentences comparing what he said matters (goals, priorities) with where the time went. Calendar hours are scheduled "
                  "time, not proof of work, so say 'scheduled' rather than 'worked'. Don't list every number; pick what matters. Then give one decision "
                  "for next week, framed as a question. Never suggest pausing or cutting a project with a deadline in the next two weeks or with sessions in booked_next_week: "
                  "those are fixed, so the decision should be about protecting time around them or about what gets moved after them. Return only JSON with keys note and decision.\n\nFACTS:\n" + json.dumps(data, ensure_ascii=False))
        try:
            completion = await chat_model.complete(session, author, [{"role": "system", "content": system},
                                                                     {"role": "user", "content": "Write this week's reality check."}], tool_schemas=[])
            parsed = _json_object(completion.text)
            note = str(parsed.get("note") or "").strip()[:1500] or note
            decision = str(parsed.get("decision") or "").strip()[:400] or decision
            model_name = completion.model
        except Exception as exc:
            log.warning("Weekly review note unavailable (%s); using the plain summary", type(exc).__name__)
    key = week_key(end_day)
    review = session.exec(select(WeeklyReview).where(WeeklyReview.week_key == key)).first() or WeeklyReview(week_key=key)
    review.content = json.dumps({**data, "note": note, "decision": decision, "author": author.name if author else "", "author_id": author.id if author else None, "model": model_name}, ensure_ascii=False)
    review.created_at = datetime.now(timezone.utc)
    session.add(review)
    session.commit()
    session.refresh(review)
    return review


def is_due(local_now: datetime) -> bool:
    """From Friday afternoon until the weekend ends, so a Mac that slept through Friday still catches up."""
    return local_now.isoweekday() in {6, 7} or (local_now.isoweekday() == 5 and local_now.hour >= 16)


def review_json(review: WeeklyReview) -> dict:
    return {"id": review.id, "week_key": review.week_key, "created_at": review.created_at.isoformat(), "content": json.loads(review.content)}
