"""Screen-shaped endpoints for the iPhone app: one request per screen, rules only, no AI (core principle 1)."""
import json
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from ... import bridge_plan, comms, crew_seats, crew_life, crew_view, daily_briefings, day_context, gym, habits, kitchen, money_view, notifications, now as now_view, observatory, library, paid_work, quarters, quests, rec, rooms, schedule, scout, shuttle, studio, tools, vault, wardrobe
from ...models import (CalendarEvent, Commitment, CrewMember, DailyBriefing, Goal, InboxItem, Nudge, Opportunity, Project,
                       ProjectTask, Room)
from ..common import session_dep
from ..progress import goal_json
from ..today import CREW_KINDS, _pending_approvals
from .auth import require_device

router = APIRouter(dependencies=[Depends(require_device)])


# ---------------------------------------------------------------- helpers

def _utc(value: datetime | None) -> str | None:
    if value is None:
        return None
    return (value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)).isoformat()


def _json(text: str, fallback):
    try:
        return json.loads(text) if text else fallback
    except (TypeError, json.JSONDecodeError):
        return fallback


def _zone(session: Session) -> ZoneInfo:
    try:
        return ZoneInfo(notifications.settings_for(session).timezone)
    except Exception:
        return ZoneInfo("Australia/Melbourne")


def _money(cents: int) -> str:
    return f"${cents / 100:,.0f}"


def _member_json(member: CrewMember | None) -> dict | None:
    if member is None:
        return None
    return {"id": member.id, "name": member.name, "role": member.role, "seat": member.seat, "color": member.color,
            "avatar": member.avatar, "avatar_spec": _json(member.avatar_spec, {}), "roams": member.roams}


def _ordered_rooms(session: Session) -> list[Room]:
    return list(session.exec(select(Room).order_by(Room.position, Room.key)).all())


def _room_json(room: Room, members: dict[int, CrewMember]) -> dict:
    return {"key": room.key, "name": room.name, "position": room.position, "state": room.state, "crew_seat": room.crew_seat,
            "crew": _member_json(members.get(room.crew_member_id)), "theme": _json(room.theme, {}),
            "modules": _json(room.modules, []), "setup_status": room.setup_status, "updated_at": _utc(room.updated_at)}


def _day_events(session: Session, day: date, zone: ZoneInfo) -> list[CalendarEvent]:
    start = datetime.combine(day, time.min, zone).astimezone(timezone.utc)
    end = datetime.combine(day + timedelta(days=1), time.min, zone).astimezone(timezone.utc)
    return list(session.exec(select(CalendarEvent).where(CalendarEvent.start_at < end, CalendarEvent.end_at > start)
                             .order_by(CalendarEvent.all_day.desc(), CalendarEvent.start_at)).all())


def _event_json(event: CalendarEvent, placer: rooms.Placer) -> dict:
    room, track = placer.place(event)
    return {"id": event.id, "title": event.title, "calendar": event.calendar_name, "color": event.calendar_color,
            "start_at": _utc(event.start_at), "end_at": _utc(event.end_at), "all_day": event.all_day, "room": room, "track": track}


def _open_opportunities(session: Session, today: date) -> list[Opportunity]:
    rows = [row for row in session.exec(select(Opportunity).where(Opportunity.pipeline_stage.in_(daily_briefings.OPEN_OPPORTUNITY_STAGES))).all()
            if not row.deadline or row.deadline >= today]
    return sorted(rows, key=lambda row: (daily_briefings.opportunity_priority(row, today), row.opportunity_fit_score or 0), reverse=True)


def _studio_quest_ids(session: Session, placer: rooms.Placer) -> set[int]:
    return {project.id for project in placer.projects.values() if placer.place(project)[0] == "studio"}


# ---------------------------------------------------------------- glances (one line + badge per room)
# Each glance also carries up to three short highlights, shown floating inside the room's window on the carousel.

def _highlight(label: str, value: str, symbol: str = "", progress: int | None = None, cents: int | None = None) -> dict:
    """`progress` (0-100) drives gauges; `cents` lets money rooms draw meters, not just text."""
    return {"label": label, "value": value, "symbol": symbol, "progress": progress, "cents": cents}


def _time_label(moment: datetime, zone: ZoneInfo) -> str:
    return schedule.aware(moment).astimezone(zone).strftime("%-I:%M %p").lower().replace(":00 ", " ")


def _glance(room: Room, session: Session, today: date, zone: ZoneInfo, placer: rooms.Placer, context: dict | None = None) -> dict:
    return {"highlights": [], **_glance_for(room, session, today, zone, placer, context)}


def _glance_for(room: Room, session: Session, today: date, zone: ZoneInfo, placer: rooms.Placer, context: dict | None) -> dict:
    key = room.key
    if key == "bridge":
        context = context if context is not None else now_view.context(session)
        primary, secondary = context.get("primary") or {}, context.get("secondary") or {}
        approvals = _pending_approvals(session)
        highlights = []
        if primary.get("title"):
            highlights.append(_highlight(primary.get("label") or "Now", primary["title"], "scope"))
        if secondary.get("title"):
            highlights.append(_highlight(secondary.get("label") or "Then", secondary["title"], "arrow.turn.down.right"))
        if approvals:
            highlights.append(_highlight("Approvals", f"{approvals} waiting", "checkmark.seal"))
        return {"line": context.get("headline") or "All clear", "detail": primary.get("title", ""),
                "badge": approvals, "highlights": highlights}
    if key == "navigation":
        events = _day_events(session, today, zone)
        now = datetime.now(timezone.utc)
        upcoming = [event for event in events if not event.all_day and schedule.aware(event.start_at) > now]
        line = f"{len(events)} event{'s' if len(events) != 1 else ''} today" if events else "Nothing booked today"
        detail = f"Next: {upcoming[0].title} at {_time_label(upcoming[0].start_at, zone)}" if upcoming else ""
        highlights = [_highlight("All day", event.title, "sun.max") for event in events if event.all_day][:1]
        highlights += [_highlight(_time_label(event.start_at, zone), event.title, "clock") for event in upcoming]
        if len(highlights) < 2:  # today is done or quiet: show what's first up tomorrow
            tomorrow = _day_events(session, today + timedelta(days=1), zone)
            highlights += [_highlight("Tomorrow" if event.all_day else f"Tomorrow {_time_label(event.start_at, zone)}",
                                      event.title, "calendar") for event in tomorrow[:2]]
        return {"line": line, "detail": detail, "badge": 0, "highlights": highlights[:3]}
    if key == "studio":
        hero = quests.board(session, today).get("hero")
        studio = _studio_quest_ids(session, placer)
        overdue = session.exec(select(ProjectTask.id).where(ProjectTask.status != "done", ProjectTask.due_date < today,
                                                            ProjectTask.project_id.in_(studio))).all() if studio else []
        active = [row for row in quests.summary(session) if row["id"] in studio and row["status"] not in quests.FINISHED]
        active.sort(key=lambda row: (row.get("quest_type") != "main", -(row.get("progress_inside") or 0)))
        highlights = [_highlight("Next", hero["title"], "scope")] if hero else []
        highlights += [_highlight("Quest", row["title"], "flag.fill", row.get("progress_inside") or 0) for row in active[:2]]
        if overdue:
            highlights.append(_highlight("Overdue", f"{len(overdue)} mission{'s' if len(overdue) != 1 else ''}", "exclamationmark.triangle.fill"))
        return {"line": f"Next: {hero['title']}" if hero else "No objective set", "detail": hero.get("quest_title", "") if hero else "",
                "badge": len(overdue), "highlights": highlights[:3]}
    if key == "vault":
        return vault.glance(session, today)
    if key == "comms":
        return comms.glance(session, today)
    if key == "wardrobe":
        return wardrobe.glance(session)
    if key == "observatory":
        return observatory.glance(session)
    if key == "kitchen":
        return kitchen.glance(session)
    if key == "gym":
        return gym.glance(session)
    if key == "quarters":
        return quarters.glance(session)
    if key == "rec":
        return rec.glance(session)
    if key == "library":
        return library.glance(session)
    if key == "shuttle":
        rows = _open_opportunities(session, today)
        new = sum(row.pipeline_stage == "new" for row in rows)
        highlights = [_highlight(row.deadline.strftime("Due %-d %b") if row.deadline else shuttle.STAGES[shuttle.phone_stage(row)][0],
                                 row.title, "briefcase.fill") for row in rows[:3]]
        return {"line": f"{new} new opportunit{'ies' if new != 1 else 'y'}" if new else f"{len(rows)} open",
                "detail": f"Top: {best[0].title}" if (best := scout.ranked([row for row in rows if row.pipeline_stage in scout.CANDIDATE_STAGES])) else "",
                "badge": new, "highlights": highlights}
    if room.setup_status != "done":
        return {"line": "Set up this room", "detail": "Coming soon", "badge": 0}
    return {"line": "", "detail": "", "badge": 0}


def _calm(session: Session) -> dict | None:
    try:
        return observatory.calm_json(session)
    except Exception:  # calm mode's moon is a nice-to-have
        return None


def _day_context(session: Session, moment: datetime | None = None) -> dict | None:
    try:
        return day_context.context(session, moment)
    except Exception:  # a calendar quirk must never stop a screen loading
        return None


# ---------------------------------------------------------------- modules

def _bridge(session: Session) -> dict:
    today = crew_life.local_today(session)
    moment = datetime.now(timezone.utc)
    try:
        free_minutes = schedule.Availability(session, moment, today).free_minutes(today)
    except Exception:  # a calendar quirk must never stop the Bridge loading
        free_minutes = None
    commitments = session.exec(select(Commitment).where(
        (Commitment.for_date == today) | ((Commitment.for_date < today) & (Commitment.for_date >= today - timedelta(days=3)) & (Commitment.status == "open"))
    ).order_by(Commitment.for_date, Commitment.id)).all()
    projects = list(session.exec(select(Project)).all())
    goals = [goal_json(session, goal, projects, today) for goal in session.exec(select(Goal).where(Goal.status == "active")).all()]
    # Crew notes come from today's saved briefing; the Bridge never asks the AI for them.
    briefing = session.exec(select(DailyBriefing).where(DailyBriefing.date_key == today.isoformat())).first()
    notes = daily_briefings.briefing_json(briefing)["content"].get("crew_notes", []) if briefing else []
    members = {member.id: member for member in session.exec(select(CrewMember)).all()}
    since = moment - timedelta(hours=48)
    activity = [{"id": nudge.id, "kind": nudge.kind, "title": nudge.title, "message": nudge.message[:400],
                 "member": _member_json(members.get(nudge.crew_member_id)), "status": nudge.status, "created_at": _utc(nudge.created_at)}
                for nudge in session.exec(select(Nudge).where(Nudge.kind.in_(CREW_KINDS), Nudge.created_at >= since)
                                          .order_by(Nudge.created_at.desc()).limit(6)).all()]
    context = _day_context(session, moment)
    now = now_view.context(session, moment)
    try:
        top = bridge_plan.top_three(session, context, today, moment)
    except Exception:  # a rule failing must never stop the Bridge loading
        top = []
    shown = {row["mission_id"] for row in top if row.get("mission_id")}
    freedom = paid_work.freedom(session, today)
    if freedom["target_cents"]:  # the freedom card shows the income goal, with its milestones
        goals = [goal for goal in goals if goal.get("tracks") != "monthly_income"]
    for item in (now.get("primary"), now.get("secondary")):
        if item and item.get("mission_id"):
            task = session.get(ProjectTask, item["mission_id"])
            project = session.get(Project, task.project_id) if task else None
            item["timer"] = bool(project) and paid_work.pay(project, task)["kind"] == "hourly"
            item.setdefault("quest_id", task.project_id if task else None)
    titles = {project.id: project.title for project in projects}
    try:
        from ... import outfits
        outfit = outfits.bridge_now(session, moment)
    except Exception:  # the morning outfit is a nice-to-have; it must never stop the Bridge
        outfit = None
    try:
        from ... import rewards
        rewards.check(session, today)
        trophies = rewards.bridge_line(session)
    except Exception:  # rewards are a nice-to-have on the Bridge
        trophies = None
    try:
        from ... import evening
        wrap = evening.wrap(session, moment)
    except Exception:  # the evening wrap is a nice-to-have; it must never stop the Bridge
        wrap = None
    try:
        from ... import week_plan
        week = week_plan.bridge_line(session, today)
    except Exception:  # Sunday planning is a nice-to-have on the Bridge
        week = None
    return {
        "evening": wrap,
        "week_plan": week,
        "trophies": trophies,
        "date": today.isoformat(),
        "context": context,
        "now": now,
        "top_three": top,
        "up_next": bridge_plan.up_next(session, today, shown),
        "brief": bridge_plan.morning_brief(session, today),
        "inbox": [bridge_plan.inbox_json(item, titles) for item in bridge_plan.open_inbox(session, limit=8)],
        "inbox_open": len(session.exec(select(InboxItem.id).where(InboxItem.status == "open")).all()),
        "projects": [{"id": project.id, "title": project.title} for project in projects if project.status in ("active", "blocked", "idea")],
        "free_minutes_today": free_minutes,
        "commitments": [item.model_dump(mode="json") for item in commitments],
        "goals": goals,
        "freedom": freedom,
        "outfit": outfit,
        "calm": _calm(session),
        "crew_notes": notes,
        "crew_activity": activity,
        "approvals_pending": _pending_approvals(session),
        "habits": _habits_now(session, moment),
        "generated_at": moment.isoformat(),
    }


def _habits_now(session: Session, moment: datetime) -> dict | None:
    try:
        return habits.for_bridge(session, moment)
    except Exception:  # a habit rule failing must never stop the Bridge loading
        return None


def _module(module_id: str, session: Session, today: date, zone: ZoneInfo, placer: rooms.Placer):
    if module_id == "bridge":
        return _bridge(session)
    if module_id == "events":
        return {"today": [_event_json(row, placer) for row in _day_events(session, today, zone)],
                "tomorrow": [_event_json(row, placer) for row in _day_events(session, today + timedelta(days=1), zone)]}
    if module_id == "quests":
        studio = _studio_quest_ids(session, placer)
        return [row for row in quests.summary(session) if row["id"] in studio and row["status"] not in quests.FINISHED]
    if module_id == "missions":
        studio = _studio_quest_ids(session, placer)
        titles = {pid: placer.projects[pid].title for pid in studio}
        grouped = tools.tasks_by_project(session)
        tasks = [task for pid in studio for task in grouped.get(pid, []) if task.status != "done"]
        tasks.sort(key=lambda task: (task.due_date or date.max, task.id))
        return [{"id": task.id, "title": task.title, "status": task.status, "section": task.section, "kind": task.kind,
                 "due_date": task.due_date.isoformat() if task.due_date else None, "estimate_minutes": task.estimate_minutes,
                 "quest_id": task.project_id, "quest_title": titles.get(task.project_id, "")} for task in tasks]
    if module_id == "money_tally":
        return money_view.tally(session)
    if module_id == "opportunities":
        return [{**tools.opportunity_brief(row), "priority": daily_briefings.opportunity_priority(row, today)}
                for row in _open_opportunities(session, today)[:10]]
    return {"title": "Set up this room", "detail": "Coming soon"}


# ---------------------------------------------------------------- routes

@router.get("/api/v2/carousel")
def carousel(session: Session = Depends(session_dep)) -> dict:
    today, zone, placer = crew_life.local_today(session), _zone(session), rooms.Placer(session)
    members = {member.id: member for member in session.exec(select(CrewMember)).all()}
    try:
        context = now_view.context(session)
    except Exception:  # the "what's on now" strip is a nice-to-have; the rooms still load without it
        context = None
    try:
        notes = {} if observatory.is_calm(session) else crew_view.room_notes(session, today)  # calm mode: no speech bubbles
    except Exception:  # crew notes are a nice-to-have
        notes = {}
    try:
        from ... import rewards
        decor = rewards.decor_by_room(session)
    except Exception:  # decorations are a nice-to-have
        decor = {}
    result = []
    for room in _ordered_rooms(session):
        try:
            glance = _glance(room, session, today, zone, placer, context)
        except Exception:  # one room's rule failing must not blank the whole carousel
            glance = {"line": "", "detail": "", "badge": 0, "highlights": []}
        result.append({**_room_json(room, members), "glance": glance, "note": notes.get(room.crew_member_id),
                       "decor": decor.get(room.key, [])})
    now = {key: context.get(key) for key in ("mode", "headline", "until")} if context else None
    return {"rooms": result, "now": now, "context": _day_context(session), "calm": _calm(session), "generated_at": datetime.now(timezone.utc).isoformat()}


class DayTypeChange(BaseModel):
    day_type: str | None = Field(default=None, description="One of the offered overrides, or null to go back to the calendar")
    for_date: date | None = None


@router.get("/api/v2/context")
def get_context(session: Session = Depends(session_dep)) -> dict:
    return day_context.context(session)


@router.put("/api/v2/context/override")
def change_day_type(body: DayTypeChange, session: Session = Depends(session_dep)) -> dict:
    day = body.for_date or crew_life.local_today(session)
    try:
        day_context.set_override(session, day, body.day_type)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))
    return day_context.context(session)


@router.get("/api/v2/bridge")
def bridge(session: Session = Depends(session_dep)) -> dict:
    return _bridge(session)


def _room_or_404(session: Session, key: str) -> Room:
    room = session.get(Room, key)
    if room is None:
        raise HTTPException(404, "Room not found")
    return room


@router.get("/api/v2/rooms/{key}")
def room_detail(key: str, session: Session = Depends(session_dep)) -> dict:
    room = _room_or_404(session, key)
    today, zone, placer = crew_life.local_today(session), _zone(session), rooms.Placer(session)
    members = {member.id: member for member in session.exec(select(CrewMember)).all()}
    modules = [{"id": module_id, "data": _module(module_id, session, today, zone, placer)} for module_id in _json(room.modules, [])]
    extra = {}
    if room.key == "studio":
        try:
            extra["nudge"] = studio.nothing_scheduled(session)
        except Exception:  # a suggestion card must never stop the room opening
            extra["nudge"] = None
    return {**_room_json(room, members), "modules": modules, **extra, "generated_at": datetime.now(timezone.utc).isoformat()}


class RoomChange(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    position: int | None = Field(default=None, ge=0)
    state: str | None = None


@router.patch("/api/v2/rooms/{key}")
def edit_room(key: str, body: RoomChange, session: Session = Depends(session_dep)) -> dict:
    room = _room_or_404(session, key)
    now = datetime.now(timezone.utc)
    if body.state is not None:
        if body.state not in rooms.STATES:
            raise HTTPException(422, "State must be on, dimmed or off")
        if room.key == "bridge" and body.state != "on":
            raise HTTPException(422, "The Bridge is home and can't be switched off")
        room.state = body.state
    if body.name is not None:
        room.name = body.name.strip()
    if body.position is not None:
        if room.key == "bridge" and body.position != 0:
            raise HTTPException(422, "The Bridge always stays at home")
        ordered = [row for row in _ordered_rooms(session) if row.key != room.key]
        bridge_first = [row for row in ordered if row.key == "bridge"]
        others = [row for row in ordered if row.key != "bridge"]
        if room.key != "bridge":
            index = max(0, min(body.position - len(bridge_first), len(others)))
            others.insert(index, room)
            for position, row in enumerate(bridge_first + others):
                if row.position != position:
                    row.position, row.updated_at = position, now
                    session.add(row)
    room.updated_at = now
    session.add(room)
    session.commit()
    if body.state == "on":
        crew_seats.fill(session)  # switching a room on brings its crew member aboard
    members = {member.id: member for member in session.exec(select(CrewMember)).all()}
    return _room_json(session.get(Room, key), members)


@router.post("/api/v2/tasks/{task_id}/done")
def tick_mission(task_id: int, session: Session = Depends(session_dep)) -> dict:
    """Tick a mission. Safe to repeat: the phone's offline queue may send it more than once."""
    task = session.get(ProjectTask, task_id)
    if task is None:
        raise HTTPException(404, "Mission not found")
    if task.status != "done":
        task = tools.update_project_task(session, task_id, {"status": "done"})
    return {"id": task.id, "title": task.title, "status": task.status, "quest_id": task.project_id, "updated_at": _utc(task.updated_at)}
