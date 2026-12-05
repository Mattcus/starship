"""What kind of day it is, what part of the day it is, and which tracks are awake. Rules only, no AI.

Day type comes from the calendar (day-job shifts, "off work" markers, shows, family plans) unless Marcus
has set an override for that date, which always wins. Segments come from his quiet hours, his commute
and the day-job shift. Tracks follow both: the day job is silent outside work hours, creative work is
boosted on days off, family time beats anything flexible, and quiet hours keep everything quiet.
"""
from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlmodel import Session, select

from . import notifications, schedule
from .models import CalendarEvent, DayOverride, ProjectTask

DAY_TYPES = {
    "office": "Office day",
    "wfh": "Work from home",
    "show": "Show day",
    "day_off": "Day off",
    "family": "Family day",
    "deep_work": "Deep-work day",
    "low_energy": "Low-energy day",
    "sick": "Sick day",
}
# What Marcus can say with one tap. Each one is stored as the day type it names.
OVERRIDES = (("day_off", "Not working today"), ("low_energy", "Low energy"), ("sick", "Sick"),
             ("family", "Family day"), ("deep_work", "Deep-work day"))
NOT_WORKING = {"day_off", "sick", "family", "deep_work"}

SEGMENTS = {
    "sleep": "Sleep", "morning": "Morning", "commute": "Commute", "work": "Work hours", "lunch": "Lunch",
    "after_work": "After work", "day": "Daytime", "evening": "Evening", "wind_down": "Wind-down",
}
LEVELS = ("off", "low", "on", "boost")
WIND_DOWN = timedelta(minutes=60)
LUNCH = (time(12, 30), time(13, 30))
NOON, EVENING = time(12, 0), time(17, 30)

OFF_WORK = re.compile(r"\b(off work|day off|annual leave|on leave|leave day|public holiday|holiday)\b", re.I)
SICK = re.compile(r"\b(sick|unwell)\b", re.I)
WFH = re.compile(r"^\s*(wfh|work from home)\b", re.I)
SHOW = re.compile(r"\b(show|performance|rehearsal|tech run|dress run|opening night|closing night|matinee|gig|concert|"
                  r"recording session|shoot day|shoot)\b", re.I)
FAMILY = re.compile(r"\b(birthday|party|gathering|christmas|xmas|grandparents|wedding|reveal|family day|family lunch|"
                    r"bbq|picnic|holiday)\b", re.I)
LONG_FAMILY = timedelta(hours=3)


# ---------------------------------------------------------------- small helpers

def _clock(text: str, fallback: time) -> time:
    try:
        return time.fromisoformat(text.strip())
    except (AttributeError, ValueError):
        return fallback


def zone_for(session: Session) -> ZoneInfo:
    try:
        return ZoneInfo(notifications.settings_for(session).timezone)
    except Exception:
        return ZoneInfo("Australia/Melbourne")


def _quiet(session: Session) -> tuple[time, time]:
    text = notifications.settings_for(session).quiet_hours or "22:00-08:00"
    start, _, end = text.partition("-")
    return _clock(start, time(22, 0)), _clock(end, time(8, 0))


def _label_time(moment: datetime) -> str:
    return moment.strftime("%-I:%M %p").lower().replace(":00 ", " ")


def override_for(session: Session, day: date) -> DayOverride | None:
    return session.get(DayOverride, day.isoformat())


def works(session: Session, day: date) -> bool:
    """False when Marcus has said he isn't working that day; the calendar decides otherwise."""
    saved = override_for(session, day)
    return not (saved and saved.day_type in NOT_WORKING)


def set_override(session: Session, day: date, day_type: str | None) -> None:
    saved = override_for(session, day)
    if day_type is None:
        if saved:
            session.delete(saved)
            session.commit()
        return
    if day_type not in dict(OVERRIDES):
        raise ValueError(f"Unknown day type: {day_type}")
    if saved:
        saved.day_type, saved.set_at = day_type, datetime.now(timezone.utc)
    else:
        saved = DayOverride(date_key=day.isoformat(), day_type=day_type)
    session.add(saved)
    session.commit()


# ---------------------------------------------------------------- the day

class Day:
    """Everything about one local date: its events, its type and its segments."""

    def __init__(self, session: Session, day: date, zone: ZoneInfo, classifier: schedule.Classifier | None = None):
        self.day, self.zone = day, zone
        self.classifier = classifier or schedule.Classifier(session)
        start = datetime.combine(day, time.min, zone)
        self.start, self.end = start, start + timedelta(days=1)
        self.events = list(session.exec(select(CalendarEvent).where(
            CalendarEvent.start_at < self.end.astimezone(timezone.utc), CalendarEvent.end_at > start.astimezone(timezone.utc))
            .order_by(CalendarEvent.start_at)).all())
        self.work = [event for event in self.events if not event.all_day and self.classifier.role(event) == "day_job"]
        self.override = override_for(session, day)
        self.fixed_tasks = [task for task in session.exec(select(ProjectTask).where(
            ProjectTask.due_date == day, ProjectTask.status != "done")).all() if schedule.is_fixed(task)]
        self.key, self.source, self.reason = self._type()
        self.working = bool(self.work) and self.key not in NOT_WORKING
        self.quiet_start, self.quiet_end = _quiet(session)
        hours = schedule.settings_for(session)
        self.commute = timedelta(minutes=max(0, getattr(hours, "commute_minutes", 45) or 0))
        self.segments = self._segments()

    def local(self, value: datetime) -> datetime:
        return schedule.aware(value).astimezone(self.zone)

    def _work_span(self) -> tuple[datetime, datetime] | None:
        if not self.work:
            return None
        return (max(self.start, min(self.local(event.start_at) for event in self.work)),
                min(self.end, max(self.local(event.end_at) for event in self.work)))

    def _type(self) -> tuple[str, str, str]:
        if self.override:
            label = dict(OVERRIDES).get(self.override.day_type, DAY_TYPES.get(self.override.day_type, ""))
            return self.override.day_type, "override", f"You said: {label}"
        titles = [(event, event.title or "") for event in self.events]
        sick = next((event for event, title in titles if SICK.search(title)), None)
        if sick:
            return "sick", "calendar", sick.title
        off = next((event for event, title in titles if OFF_WORK.search(title)), None)
        show = next((event for event, title in titles if SHOW.search(title) and self.classifier.role(event) == "project"), None)
        show_title = show.title if show else next((task.title for task in self.fixed_tasks), "")
        if show_title:
            return "show", "calendar", show_title
        if self.work and not off:
            span = self._work_span()
            kind = "wfh" if all(WFH.match(event.title or "") for event in self.work) else "office"
            where = self.work[0].calendar_name or "Work"
            return kind, "calendar", f"{where} {_label_time(span[0])}–{_label_time(span[1])}"
        family = next((event for event, title in titles if self.classifier.role(event) == "personal" and (
            FAMILY.search(title) or (not event.all_day and schedule.aware(event.end_at) - schedule.aware(event.start_at) >= LONG_FAMILY))), None)
        if family:
            return "family", "calendar", family.title
        if off:
            return "day_off", "calendar", off.title
        return "day_off", "calendar", "No day-job shift today"

    def _at(self, clock: time, day: date | None = None) -> datetime:
        return datetime.combine(day or self.day, clock, self.zone)

    def _segments(self) -> list[dict]:
        wake = self._at(self.quiet_end)
        sleep = self._at(self.quiet_start)
        if self.quiet_start <= self.quiet_end:  # quiet starts after midnight
            sleep = min(self.end, sleep + timedelta(days=1))
        wind = max(wake, sleep - WIND_DOWN)
        plan: list[tuple[str, datetime, datetime]] = [("sleep", self.start, wake)]
        span = self._work_span() if self.working else None
        if span:
            work_start, work_end = span
            commute = self.commute if self.key != "wfh" else timedelta(0)
            plan.append(("morning", wake, work_start - commute))
            if commute:
                plan.append(("commute", work_start - commute, work_start))
            lunch_start, lunch_end = self._at(LUNCH[0]), self._at(LUNCH[1])
            if work_start < lunch_start and lunch_end < work_end and work_end - work_start >= timedelta(hours=5):
                plan += [("work", work_start, lunch_start), ("lunch", lunch_start, lunch_end), ("work", lunch_end, work_end)]
            else:
                plan.append(("work", work_start, work_end))
            if commute:
                plan.append(("commute", work_end, work_end + commute))
            plan.append(("after_work", work_end + commute, wind))
        else:
            plan += [("morning", wake, self._at(NOON)), ("day", self._at(NOON), self._at(EVENING)), ("evening", self._at(EVENING), wind)]
        plan += [("wind_down", wind, sleep), ("sleep", sleep, self.end)]
        result: list[dict] = []
        cursor = self.start
        for key, start, end in plan:
            start, end = max(start, cursor), min(end, self.end)
            if end <= start:
                continue
            if result and result[-1]["key"] == key:
                result[-1]["_end"] = end
            else:
                result.append({"key": key, "label": SEGMENTS[key], "_start": start, "_end": end})
            cursor = end
        return result

    def segment_at(self, moment: datetime) -> tuple[dict | None, dict | None]:
        local = moment.astimezone(self.zone)
        for index, segment in enumerate(self.segments):
            if segment["_start"] <= local < segment["_end"]:
                return segment, (self.segments[index + 1] if index + 1 < len(self.segments) else None)
        return None, None

    def family_now(self, moment: datetime) -> bool:
        return any(not event.all_day and self.classifier.role(event) == "personal"
                   and schedule.aware(event.start_at) <= moment < schedule.aware(event.end_at)
                   and (FAMILY.search(event.title or "") or "family" in (event.title or "").casefold())
                   for event in self.events)


# ---------------------------------------------------------------- tracks

BASE = {  # segment: (day_job, creative, life)
    "sleep": ("off", "off", "off"),
    "morning": ("off", "on", "on"),
    "commute": ("off", "on", "low"),
    "work": ("on", "low", "low"),
    "lunch": ("low", "on", "on"),
    "after_work": ("off", "on", "on"),
    "day": ("off", "on", "on"),
    "evening": ("off", "on", "on"),
    "wind_down": ("off", "low", "on"),
}


def _cap(level: str, most: str) -> str:
    return level if LEVELS.index(level) <= LEVELS.index(most) else most


def tracks(day_type: str, segment: str, quiet: bool = False, family_now: bool = False) -> dict:
    """Which tracks may speak right now, from off to boost."""
    if quiet or segment == "sleep":
        return {"day_job": "off", "creative": "off", "life": "off"}
    day_job, creative, life = BASE.get(segment, ("off", "on", "on"))
    flexible = segment not in {"work", "wind_down"}
    if day_type in {"day_off", "deep_work"} and flexible:
        creative = "boost"
    if day_type == "show" and flexible:
        creative = "boost"
    if day_type == "deep_work":
        life = _cap(life, "low")
    if day_type == "family":
        life, creative = "boost", _cap(creative, "low")
    if day_type == "low_energy":
        creative = _cap(creative, "low")
    if day_type == "sick":
        day_job, creative, life = "off", "off", "low"
    if family_now:  # family time beats anything flexible
        life, creative = "boost", "off"
    return {"day_job": day_job, "creative": creative, "life": life}


# ---------------------------------------------------------------- the answer

def _segment_json(segment: dict | None) -> dict | None:
    if not segment:
        return None
    return {"key": segment["key"], "label": segment["label"],
            "start": segment["_start"].astimezone(timezone.utc).isoformat(), "end": segment["_end"].astimezone(timezone.utc).isoformat()}


def _in_quiet(local: datetime, start: time, end: time) -> bool:
    current = local.time()
    return start <= current < end if start < end else current >= start or current < end


def context(session: Session, now: datetime | None = None) -> dict:
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    zone = zone_for(session)
    local = now.astimezone(zone)
    day = Day(session, local.date(), zone)
    segment, following = day.segment_at(now)
    quiet = _in_quiet(local, day.quiet_start, day.quiet_end)
    segment_key = segment["key"] if segment else "day"
    span = day._work_span() if day.working else None
    return {
        "date": day.day.isoformat(),
        "local_time": local.isoformat(),
        "day_type": {"key": day.key, "label": DAY_TYPES.get(day.key, day.key), "source": day.source, "reason": day.reason},
        "segment": _segment_json(segment),
        "next_segment": _segment_json(following),
        "segments": [_segment_json(row) for row in day.segments],
        "work_hours": {"start": span[0].astimezone(timezone.utc).isoformat(), "end": span[1].astimezone(timezone.utc).isoformat()} if span else None,
        "quiet": quiet,
        "tracks": tracks(day.key, segment_key, quiet, day.family_now(now)),
        "overrides": [{"key": key, "label": label, "active": day.source == "override" and day.key == key} for key, label in OVERRIDES],
    }
