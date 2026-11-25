"""iCloud-compatible CalDAV access for calendar sync and approved work blocks."""
import os
import re
import time as time_module
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo


def configuration() -> dict:
    legacy_calendar = os.getenv("CALDAV_CALENDAR_NAME", "")
    return {
        "url": os.getenv("CALDAV_URL", "https://caldav.icloud.com"),
        "username": os.getenv("CALDAV_USERNAME", ""),
        "password": os.getenv("CALDAV_PASSWORD", ""),
        # Read calendars are comma separated, or "*" to use every calendar.
        # Keep the old single-calendar setting as a backwards-compatible default.
        "read_calendar_names": os.getenv("CALDAV_READ_CALENDAR_NAMES", legacy_calendar or "*"),
        "write_calendar_name": os.getenv("CALDAV_WRITE_CALENDAR_NAME", legacy_calendar or ""),
    }


def configured() -> bool:
    values = configuration()
    return bool(values["username"] and values["password"])


def working_hours() -> dict:
    return {
        "timezone": os.getenv("APP_TIMEZONE", "Australia/Melbourne"),
        "start": os.getenv("WORKDAY_START", "09:00"),
        "end": os.getenv("WORKDAY_END", "17:00"),
        "days": [int(day) for day in os.getenv("WORKDAYS", "1,2,3,4,5").split(",") if day.strip().isdigit()],
    }


def all_day_events_block() -> bool:
    """All-day entries (holidays, birthdays, reminders) are not busy time unless configured."""
    return os.getenv("ALL_DAY_EVENTS_BLOCK", "false").strip().lower() == "true"


def busy_event_clause():
    """SQL condition selecting cached events that occupy working time."""
    from sqlalchemy import true
    from .models import CalendarEvent
    return true() if all_day_events_block() else CalendarEvent.all_day.is_(False)


def _calendars(read_setting: str | None = None):
    if not configured():
        raise RuntimeError("Add your Apple ID and an app-specific password to backend/.env to connect iCloud Calendar.")
    from caldav import DAVClient
    values = configuration()
    client = DAVClient(url=values["url"], username=values["username"], password=values["password"], timeout=25)
    available = client.principal().get_calendars()
    if not available:
        raise RuntimeError("No calendars were returned by the CalDAV account.")

    def name(item):
        return str(item.get_display_name() or item.name).strip()

    by_name = {name(item).casefold(): item for item in available}
    read_setting = (read_setting if read_setting is not None else values["read_calendar_names"]).strip()
    read_calendars = list(available) if read_setting == "*" else []
    if read_setting != "*":
        requested = [part.strip() for part in read_setting.split(",") if part.strip()]
        missing = [item for item in requested if item.casefold() not in by_name]
        if missing:
            names = ", ".join(name(item) for item in available)
            raise RuntimeError(f"Read calendar(s) not found: {', '.join(missing)}. Available calendars: {names}.")
        read_calendars = [by_name[item.casefold()] for item in requested]

    write_setting = values["write_calendar_name"].strip()
    if not write_setting:
        raise RuntimeError("Set CALDAV_WRITE_CALENDAR_NAME in backend/.env to the calendar Starship may add approved work blocks to.")
    write_calendar = by_name.get(write_setting.casefold())
    if write_calendar is None:
        names = ", ".join(name(item) for item in available)
        raise RuntimeError(f"Write calendar '{write_setting}' was not found. Available calendars: {names}.")
    if not read_calendars:
        raise RuntimeError("Set CALDAV_READ_CALENDAR_NAMES to '*' or one or more calendar names in backend/.env.")
    # Whatever Starship writes must also show up in Starship.
    if not any(str(item.url) == str(write_calendar.url) for item in read_calendars):
        read_calendars.append(write_calendar)
    return client, read_calendars, write_calendar


def _utc(value: datetime | date, timezone_name: str) -> datetime:
    tz = ZoneInfo(timezone_name)
    if isinstance(value, date) and not isinstance(value, datetime):
        return datetime.combine(value, time.min, tzinfo=tz).astimezone(timezone.utc)
    if value.tzinfo is None:
        value = value.replace(tzinfo=tz)
    return value.astimezone(timezone.utc)


def event_time_fields(start_at: datetime, end_at: datetime, *, all_day: bool = False) -> dict:
    """Return explicit local-time fields for AI context while retaining UTC audit values."""
    timezone_name = working_hours()["timezone"]
    zone = ZoneInfo(timezone_name)
    start_utc = start_at.replace(tzinfo=timezone.utc) if start_at.tzinfo is None else start_at.astimezone(timezone.utc)
    end_utc = end_at.replace(tzinfo=timezone.utc) if end_at.tzinfo is None else end_at.astimezone(timezone.utc)
    start_local, end_local = start_utc.astimezone(zone), end_utc.astimezone(zone)
    return {
        "start_at": start_local.isoformat(),
        "end_at": end_local.isoformat(),
        "local_date": start_local.date().isoformat(),
        "weekday": start_local.strftime("%A"),
        "timezone": timezone_name,
        "all_day": all_day,
        "utc_start_at": start_utc.isoformat(),
        "utc_end_at": end_utc.isoformat(),
    }


def _calendar_color(calendar) -> str:
    """Read iCloud's calendar colour property when the server exposes it."""
    try:
        from caldav.elements.ical import CalendarColor
        properties = calendar.get_properties([CalendarColor()])
        value = str(properties.get("{http://apple.com/ns/ical/}calendar-color") or "").strip()
        return value if re.fullmatch(r"#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?", value) else ""
    except Exception:
        return ""


def _fetch_events_once(start: datetime, end: datetime, read_setting: str | None = None) -> tuple[str, list[dict]]:
    """Fetch and normalize events in the requested date range."""
    client, calendars, _ = _calendars(read_setting)
    timezone_name = working_hours()["timezone"]
    result = []
    for calendar in calendars:
        calendar_name = str(calendar.get_display_name() or calendar.name).strip()
        calendar_color = _calendar_color(calendar)
        resources = calendar.search(start=start, end=end, event=True, expand=True)
        for resource in resources:
            try:
                component = next((part for part in resource.get_icalendar_instance().subcomponents if part.name == "VEVENT"), None)
                if component is None:
                    continue
                start_value = component.decoded("DTSTART")
                end_value = component.decoded("DTEND") if component.get("DTEND") else (
                    start_value + timedelta(days=1) if isinstance(start_value, date) and not isinstance(start_value, datetime)
                    else start_value + timedelta(hours=1)
                )
                uid = str(component.get("UID") or resource.url)
                start_at, end_at = _utc(start_value, timezone_name), _utc(end_value, timezone_name)
                result.append({
                    "external_key": f"{calendar.url}/{uid}/{start_at.isoformat()}", "uid": uid,
                    "calendar_url": str(calendar.url), "calendar_name": calendar_name, "calendar_color": calendar_color,
                    "title": str(component.get("SUMMARY") or "Untitled event"),
                    "description": str(component.get("DESCRIPTION") or ""),
                    "start_at": start_at, "end_at": end_at,
                    "all_day": isinstance(start_value, date) and not isinstance(start_value, datetime),
                })
            except Exception:
                continue
    return ", ".join(str(item.get_display_name() or item.name).strip() for item in calendars), result


def available_calendars() -> dict:
    """Every calendar on the iCloud account, for choosing which ones Starship reads."""
    if not configured():
        raise RuntimeError("Add your Apple ID and an app-specific password to backend/.env to connect iCloud Calendar.")
    from caldav import DAVClient
    values = configuration()
    client = DAVClient(url=values["url"], username=values["username"], password=values["password"], timeout=25)
    names = sorted({str(item.get_display_name() or item.name).strip() for item in client.principal().get_calendars()} - {""}, key=str.casefold)
    return {"names": names, "write": values["write_calendar_name"].strip()}


def chosen_read_setting(session) -> str | None:
    """The calendars picked in the app, as the comma list _calendars understands; None means .env decides."""
    import json
    from .models import ScheduleSettings
    saved = session.get(ScheduleSettings, 1)
    if saved and saved.read_calendars:
        try:
            names = [str(name) for name in json.loads(saved.read_calendars) if str(name).strip()]
        except ValueError:
            return None
        return ", ".join(names) if names else None
    return None


def fetch_events(start: datetime, end: datetime, read_setting: str | None = None) -> tuple[str, list[dict]]:
    """Retry transient read failures; never retry writes because they could duplicate events."""
    for attempt in range(3):
        try:
            return _fetch_events_once(start, end, read_setting)
        except RuntimeError:
            raise
        except Exception:
            if attempt == 2:
                raise
            time_module.sleep(1 + attempt * 2)
    raise RuntimeError("Calendar sync did not complete.")


async def sync_cached_calendar(session, start: datetime | None = None, end: datetime | None = None) -> dict:
    """Read iCloud events for a window and mirror them into the local cache.

    Read-only towards iCloud. Raises RuntimeError for configuration problems
    and other exceptions for network/server failures; the cache is unchanged
    unless the whole read succeeds.
    """
    import asyncio
    from sqlmodel import select
    from .models import CalendarEvent, CalendarSyncStatus

    now = datetime.now(timezone.utc)
    start = start or now - timedelta(days=14)
    end = end or now + timedelta(days=60)
    calendar_name, remote_events = await asyncio.to_thread(fetch_events, start, end, chosen_read_setting(session))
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


def create_event(title: str, start_at: datetime | date, end_at: datetime | date, description: str, weekly: bool = False) -> str:
    """Write an approved event. Dates (not datetimes) make an all-day event; weekly repeats it every week."""
    from .runtime import preview_mode
    if preview_mode():
        raise RuntimeError("Preview mode does not write to iCloud Calendar.")
    client, _, calendar = _calendars()
    timezone_name = working_hours()["timezone"]
    if isinstance(start_at, datetime):
        local_start = start_at.astimezone(ZoneInfo(timezone_name))
        local_end = end_at.astimezone(ZoneInfo(timezone_name))
    else:
        local_start, local_end = start_at, end_at
    extra = {"rrule": {"FREQ": "WEEKLY"}} if weekly else {}
    event = calendar.add_event(dtstart=local_start, dtend=local_end, summary=title, description=description, **extra)
    component = next((part for part in event.get_icalendar_instance().subcomponents if part.name == "VEVENT"), None)
    return str(component.get("UID") if component else "")


def remember_created_event(session, block, uid: str) -> None:
    """Show a just-approved block in the calendar now; the next sync replaces this copy with the real event."""
    from sqlmodel import select
    from .models import CalendarEvent

    calendar_name = configuration()["write_calendar_name"].strip()
    known = session.exec(select(CalendarEvent).where(CalendarEvent.calendar_name == calendar_name)).first()
    start_at, end_at = (value if value.tzinfo else value.replace(tzinfo=timezone.utc) for value in (block.start_at, block.end_at))
    session.add(CalendarEvent(external_key=f"new/{uid}/{start_at.isoformat()}", uid=uid, calendar_url=known.calendar_url if known else "",
                              calendar_name=calendar_name, calendar_color=known.calendar_color if known else "", title=block.title,
                              description=block.reason, start_at=start_at, end_at=end_at, all_day=False,
                              synced_at=datetime.now(timezone.utc)))


def availability(start: datetime, end: datetime) -> dict:
    """Describe work windows for the requested period; event conflicts are checked separately."""
    hours = working_hours()
    zone = ZoneInfo(hours["timezone"])
    start_time, end_time = time.fromisoformat(hours["start"]), time.fromisoformat(hours["end"])
    days = []
    current = start.astimezone(zone).date()
    final = end.astimezone(zone).date()
    while current <= final:
        days.append({"date": current.isoformat(), "working": current.isoweekday() in hours["days"], "start": start_time.isoformat(), "end": end_time.isoformat()})
        current += timedelta(days=1)
    return {"timezone": hours["timezone"], "days": days}


def context(session) -> str:
    """Return a compact cached agenda snapshot for the crew prompt."""
    from sqlmodel import select
    from .models import CalendarEvent, ProposedBlock

    now = datetime.now(timezone.utc)
    events = session.exec(select(CalendarEvent).where(CalendarEvent.end_at >= now, CalendarEvent.start_at < now + timedelta(days=21)).order_by(CalendarEvent.start_at)).all()
    blocks = session.exec(select(ProposedBlock).where(ProposedBlock.status == "proposed", ProposedBlock.end_at >= now).order_by(ProposedBlock.start_at)).all()
    from . import schedule
    hours = working_hours()
    classifier = schedule.Classifier(session)
    settings = schedule.settings_for(session)
    today = datetime.now(ZoneInfo(hours["timezone"])).date()
    focus = schedule.focus_on(schedule.focus_projects(session), today)
    lines = [f"Marcus's creative work hours: weekdays {settings.weekday_start}-{settings.weekday_end}" + (f", weekends {settings.weekend_start}-{settings.weekend_end}" if settings.weekends else ", not weekends")
             + f" ({hours['timezone']}), with the calendar deciding what's free inside them. Calendar connected: {configured()}."
             + (f" Main focus right now: {', '.join(project.title for project in focus)}; he still has spare time around it, so fit small pieces of other work into genuine gaps." if focus else ""),
             "Day-job and personal events are just busy time: don't suggest preparing for them, and don't treat them as projects.",
             f"Calendar event times below are already converted to {hours['timezone']}; use the supplied local weekday and date, and do not reinterpret them as UTC or guess weekdays. All-day events occupy their local date only; their midnight timestamp is not a timed appointment." + (" Treat all-day events as busy for the whole day." if all_day_events_block() else " All-day events are reminders such as holidays or birthdays, not busy time; do not treat them as blocking work blocks.")]
    if not events:
        lines.append("No cached calendar events. Do not assume the calendar is clear unless it has been synced.")
    else:
        if any(classifier.role(row) == "routine" for row in events):
            lines.append("Routine events (sleep, meals, showers and the like) are already counted as busy time. Don't mention them, remind Marcus about them or plan around them out loud.")
        for event in [row for row in events if classifier.role(row) not in {"reminder", "routine"}][:40]:
            fields = event_time_fields(event.start_at, event.end_at, all_day=event.all_day)
            if event.all_day:
                when = f"{fields['weekday']} {fields['local_date']} (all day, {fields['timezone']})"
            else:
                start_local = datetime.fromisoformat(fields["start_at"])
                end_local = datetime.fromisoformat(fields["end_at"])
                when = f"{fields['weekday']} {fields['local_date']}, {start_local.strftime('%I:%M %p')}–{end_local.strftime('%I:%M %p')} {fields['timezone']}"
            project = classifier.projects.get(classifier.project_id(event))
            label = f"Booked for {project.title}" if project else "Day job" if classifier.role(event) == "day_job" else "Busy"
            lines.append(f"{label}: {when} — {event.title}")
    for block in blocks[:20]:
        fields = event_time_fields(block.start_at, block.end_at)
        start_local = datetime.fromisoformat(fields["start_at"])
        end_local = datetime.fromisoformat(fields["end_at"])
        lines.append(f"Already proposed: {fields['weekday']} {fields['local_date']}, {start_local.strftime('%I:%M %p')}–{end_local.strftime('%I:%M %p')} {fields['timezone']} — {block.title}")
    return "\n".join(lines)
