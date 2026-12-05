"""What Marcus should be doing right now, read from the calendar, the time of day and the quests.

At work: the day job comes first, with a creative mission to dip into in between.
In an event: that event, and what's next after it.
Free: the objective, sized to the time there actually is, then what follows.
Late or in quiet hours: rest, and what tomorrow starts with.
"""
from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlmodel import Session, select

from . import calendar_service, day_context, notifications, quests, schedule
from .models import CalendarEvent, Project

SOON = timedelta(minutes=20)       # an event this close is what's next, not a work window
SHORT_GAP = timedelta(minutes=45)  # less free time than this gets a small step, not a whole mission


def _clock(moment: datetime) -> str:
    return moment.strftime("%-I:%M %p").lower().replace(":00 ", " ")


def _span(delta: timedelta) -> str:
    minutes = max(0, int(delta.total_seconds() // 60))
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h {minutes:02d}m" if hours else f"{minutes} min"


def _in_quiet_hours(local: datetime, quiet: str) -> bool:
    try:
        start_text, end_text = quiet.split("-", 1)
        start, end = time.fromisoformat(start_text.strip()), time.fromisoformat(end_text.strip())
    except ValueError:
        return False
    current = local.time()
    return start <= current < end if start < end else current >= start or current < end


def _mission(row: dict | None, label: str = "") -> dict | None:
    if not row:
        return None
    return {"kind": "mission", "label": label, "title": row["title"], "quest": row.get("quest_title") or row.get("quest") or "",
            "quest_id": row.get("quest_id"), "mission_id": row.get("mission_id"), "detail": row.get("detail") or "",
            "next_step": row.get("next_step") or "", "ongoing": row.get("kind") == "ongoing"}


def _step_of(hero: dict | None, label: str) -> dict | None:
    """The smallest useful piece of the objective: its next step if it has steps, otherwise the mission itself."""
    if not hero:
        return None
    item = _mission(hero, label)
    if hero.get("next_step"):
        item.update(title=hero["next_step"], detail=f"Next step of {hero['title']}", kind="step")
    return item


def context(session: Session, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    settings = notifications.settings_for(session)
    try:
        zone = ZoneInfo(settings.timezone)
    except Exception:
        zone = ZoneInfo(calendar_service.working_hours()["timezone"])
    local = now.astimezone(zone)
    today = local.date()
    classifier = schedule.Classifier(session)
    hours = schedule.settings_for(session)

    window_end = datetime.combine(today + timedelta(days=2), time.min, zone).astimezone(timezone.utc)
    events = [event for event in session.exec(select(CalendarEvent).where(CalendarEvent.end_at > now, CalendarEvent.start_at < window_end)
                                              .order_by(CalendarEvent.start_at)).all()
              if not event.all_day and classifier.blocks_time(event)]
    current_all = [event for event in events if schedule.aware(event.start_at) <= now]
    routine_now = [event for event in current_all if classifier.role(event) == "routine"]
    current = [event for event in current_all if classifier.role(event) != "routine"]  # anything real wins over a routine
    upcoming_all = [event for event in events if schedule.aware(event.start_at) > now]
    upcoming = [event for event in upcoming_all if classifier.role(event) != "routine"]
    next_event = upcoming[0] if upcoming else None
    next_any = upcoming_all[0] if upcoming_all else None  # routines still end a stretch of free time
    next_info = ({"title": next_event.title, "at": schedule.aware(next_event.start_at).isoformat(),
                  "when": _clock(schedule.aware(next_event.start_at).astimezone(zone)) if schedule.aware(next_event.start_at).astimezone(zone).date() == today
                  else f"{schedule.aware(next_event.start_at).astimezone(zone):%a} {_clock(schedule.aware(next_event.start_at).astimezone(zone))}"}
                 if next_event else None)

    board = quests.board(session, today)
    hero = board.get("hero")
    after = quests.next_missions(session, today, skip={hero["mission_id"]} if hero else None, limit=2)
    day_job = next((quest for quest in session.exec(select(Project).where(Project.is_day_job.is_(True))).all()), None)
    result = {"mode": "free", "headline": "", "until": None, "primary": None, "secondary": None, "next_event": next_info,
              "local_time": local.isoformat(), "day_job_quest_id": day_job.id if day_job else None}

    if not day_context.works(session, today):  # Marcus said he isn't working today: shifts are just time, not work
        current = [event for event in current if classifier.role(event) != "day_job"]
    work = [event for event in current if classifier.role(event) == "day_job"]
    if work:
        shift = max(work, key=lambda event: schedule.aware(event.end_at))
        ends = schedule.aware(shift.end_at).astimezone(zone)
        jobs = quests.day_job_missions(session, today, limit=1)
        # "Work (BRX)" reads as "Work", with BRX shown above it as the quest.
        plain = re.sub(rf"\s*[(\[]?{re.escape(shift.calendar_name)}[)\]]?\s*", " ", shift.title, flags=re.I).strip(" -·") or shift.title
        primary = _mission(jobs[0], "Work") if jobs else {"kind": "day_job", "label": "Work", "title": plain, "quest": shift.calendar_name,
                                                          "detail": f"Until {_clock(ends)}", "quest_id": None, "mission_id": None}
        if jobs and jobs[0].get("next_step"):
            primary["detail"] = f"Next step: {jobs[0]['next_step']}"
        result.update(mode="work", headline=f"At work · until {_clock(ends)}", until=ends.isoformat(), primary=primary,
                      secondary=_step_of(hero, "In between"))
        return result

    if current:
        event = max(current, key=lambda row: schedule.aware(row.end_at))
        ends = schedule.aware(event.end_at).astimezone(zone)
        project = classifier.projects.get(classifier.project_id(event))
        result.update(mode="event", headline=f"{event.title} · until {_clock(ends)}", until=ends.isoformat(),
                      primary={"kind": "event", "label": "Now", "title": event.title, "quest": project.title if project else event.calendar_name,
                               "quest_id": project.id if project else None, "mission_id": None, "detail": f"Until {_clock(ends)}"},
                      secondary=_mission(hero, "After this"))
        return result

    day_end = datetime.combine(today, time.fromisoformat(hours.weekend_end if today.isoweekday() >= 6 else hours.weekday_end), zone)
    if routine_now and not _in_quiet_hours(local, settings.quiet_hours) and local < day_end:
        # A routine is on (dinner, say): no fuss, just what comes after it.
        routine = max(routine_now, key=lambda row: schedule.aware(row.end_at))
        ends = schedule.aware(routine.end_at).astimezone(zone)
        result.update(mode="routine", headline=f"{routine.title} · until {_clock(ends)}", until=ends.isoformat(),
                      primary=_mission(hero, f"After {routine.title.lower()}"), secondary=_mission(after[0], "Then") if after else None)
        return result
    if _in_quiet_hours(local, settings.quiet_hours) or local >= day_end:
        early = local.hour < 12  # quiet hours after midnight: the day hasn't started yet
        day = today if early else today + timedelta(days=1)
        word = "Today" if early else "Tomorrow"
        first = next((event for event in upcoming if schedule.aware(event.start_at).astimezone(zone).date() == day), None)
        first_line = (f"{word} starts with {first.title} at {_clock(schedule.aware(first.start_at).astimezone(zone))}" if first
                      else f"Nothing booked first thing {word.lower()}")
        result.update(mode="rest", headline="Not started yet" if early else "Done for today", primary=_mission(hero, "First up"),
                      secondary={"kind": "note", "label": "First thing", "title": first_line, "quest": "", "quest_id": None, "mission_id": None, "detail": ""})
        return result

    free_until = min(schedule.aware(next_any.start_at).astimezone(zone), day_end) if next_any else day_end
    gap = free_until - local
    if next_event and schedule.aware(next_event.start_at) - now <= SOON:
        result.update(mode="soon", headline=f"{next_event.title} in {_span(schedule.aware(next_event.start_at) - now)}",
                      until=schedule.aware(next_event.start_at).astimezone(zone).isoformat(),
                      primary={"kind": "event", "label": "Next", "title": next_event.title, "quest": next_event.calendar_name, "quest_id": None,
                               "mission_id": None, "detail": f"Starts {_clock(schedule.aware(next_event.start_at).astimezone(zone))}"},
                      secondary=_mission(hero, "After that"))
        return result

    headline = f"Free until {_clock(free_until)} · {_span(gap)}" if next_any and free_until < day_end else f"Free · {_span(gap)} left today"
    primary = _step_of(hero, "Quick win") if gap < SHORT_GAP and hero and hero.get("next_step") else _mission(hero, "Now")
    result.update(mode="free", headline=headline, until=free_until.isoformat(), primary=primary,
                  secondary=_mission(after[0], "Then") if after else None)
    return result
