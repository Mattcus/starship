"""What Marcus's time is really like: calendar roles, event-to-project links, fixed dates, main focus and free time."""
import os
import re
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlmodel import Session, select

from . import calendar_service
from .models import CalendarEvent, CalendarRole, EventRule, Project, ProjectTask, ProposedBlock, ScheduleSettings

# routine: everyday things like sleep, meals or a shower. They count as busy time and nothing else:
# never a quest or task, never reminded, and anything else at the same time simply wins.
ROLES = ("project", "day_job", "personal", "routine", "reminder")
BUFFER = timedelta(minutes=15)
MIN_BLOCK = timedelta(minutes=30)
# Words that describe the medium rather than name the project, so "Bravado rehearsal" still counts towards "Bravado Score".
GENERIC_WORDS = {"score", "project", "film", "game", "album", "musical", "show", "the", "a", "an", "short", "feature"}
SESSION_WORDS = {"session", "sessions", "work", "working", "block", "time", "focus"}
FIXED_TITLE = re.compile(r"^(?:opening night|closing night|(?:preview|show|performance|matinee|gig|concert|shoot day|shoot)(?: \d+)?)$", re.I)
UNTIMED_FIXED_START = time(17, 0)
DEFAULT_FIXED_MINUTES = 240
WRITTEN_DATE = re.compile(r"^\s*(?:(\d{1,2})(?:st|nd|rd|th)?\s+([a-z]{3,9})|([a-z]{3,9})\s+(\d{1,2})(?:st|nd|rd|th)?)(?:,?\s+(\d{4}))?\s*$", re.I)
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")


def aware(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def is_fixed(task: ProjectTask) -> bool:
    return task.kind == "fixed" or (not task.kind and bool(FIXED_TITLE.match(task.title.strip())))


def written_date(text: str, after: date) -> date | None:
    """Read a date written in plain words, such as "6th Nov". With no year, it's the next one on or after `after`."""
    match = WRITTEN_DATE.match(text or "")
    if not match:
        return None
    day, month_name = (match.group(1), match.group(2)) if match.group(1) else (match.group(4), match.group(3))
    prefix = month_name[:3].lower()
    if prefix not in MONTHS:
        return None
    try:
        if match.group(5):
            return date(int(match.group(5)), MONTHS.index(prefix) + 1, int(day))
        found = date(after.year, MONTHS.index(prefix) + 1, int(day))
        return found if found >= after else date(after.year + 1, found.month, found.day)
    except ValueError:
        return None


def adopt_written_dates(session: Session) -> None:
    """Fixed dates are often typed into a task's details. Put them in the date field, where planning can use them."""
    for task in session.exec(select(ProjectTask).where(ProjectTask.due_date.is_(None), ProjectTask.description != "")).all():
        if is_fixed(task):
            found = written_date(task.description, aware(task.created_at).date())
            if found:
                task.due_date = found
                session.add(task)
    session.commit()


def title_keys(title: str) -> list[str]:
    title = title.casefold().strip()
    keys = {title, title.split(":")[0].strip()}
    words = [word for word in re.findall(r"[\w'’-]+", title.split(":")[0]) if word not in GENERIC_WORDS]
    if words:
        keys.add(" ".join(words))
    return sorted((key for key in keys if len(key) >= 4), key=len, reverse=True)


def match_project(title: str, keys: list[tuple[str, int]]) -> int | None:
    text = title.casefold()
    return next((project_id for key, project_id in keys if re.search(rf"(?<!\w){re.escape(key)}(?!\w)", text)), None)


def project_keys(projects: list[Project]) -> list[tuple[str, int]]:
    return sorted(((key, project.id) for project in projects for key in title_keys(project.title)), key=lambda pair: len(pair[0]), reverse=True)


def rule_key(title: str) -> str:
    return " ".join(re.findall(r"\w+", title.casefold()))


def guess_role(name: str, titles: list[str], keys: list[tuple[str, int]], write_calendar: str = "") -> str:
    """A sensible first guess from what's on the calendar; Settings can overrule it."""
    if name and name == write_calendar:
        return "project"
    if not titles:
        return "personal"
    day_job = sum(1 for title in titles if re.match(r"(?:work|wfh)\b", title.casefold()))
    if day_job * 2 >= len(titles):
        return "day_job"
    if any(match_project(title, keys) for title in titles):
        return "project"
    return "personal"


class Classifier:
    """Answers what each calendar event means. Build it once per request; it loads what it needs up front."""

    def __init__(self, session: Session):
        projects = list(session.exec(select(Project)).all())
        self.keys = project_keys(projects)
        self.projects = {project.id: project for project in projects}
        self.saved = {row.calendar_name: row for row in session.exec(select(CalendarRole)).all()}
        self.rules = {row.title_key: row for row in session.exec(select(EventRule)).all()}
        self.block_projects = {block.external_uid: block.project_id for block in session.exec(select(ProposedBlock).where(
            ProposedBlock.status == "approved", ProposedBlock.external_uid != "")).all() if block.project_id}
        self._write_calendar = calendar_service.configuration()["write_calendar_name"]
        self._session = session
        self._guesses: dict[str, str] = {}

    def role_of(self, calendar_name: str) -> str:
        saved = self.saved.get(calendar_name)
        if saved:
            return saved.role
        if calendar_name not in self._guesses:
            titles = list(self._session.exec(select(CalendarEvent.title).where(CalendarEvent.calendar_name == calendar_name).limit(200)).all())
            self._guesses[calendar_name] = guess_role(calendar_name, titles, self.keys, self._write_calendar)
        return self._guesses[calendar_name]

    def role(self, event: CalendarEvent) -> str:
        return self.role_of(event.calendar_name)

    def project_id(self, event: CalendarEvent) -> int | None:
        rule = self.rules.get(rule_key(event.title))
        if rule and rule.project_id:
            return rule.project_id
        if event.uid in self.block_projects:
            return self.block_projects[event.uid]
        if self.role(event) in {"day_job", "reminder", "routine"}:
            return None
        match = match_project(event.title, self.keys)
        if match:
            return match
        saved = self.saved.get(event.calendar_name)
        return saved.project_id if saved else None

    def important(self, event: CalendarEvent) -> bool:
        rule = self.rules.get(rule_key(event.title))
        return bool(rule and rule.important)

    def blocks_time(self, event: CalendarEvent) -> bool:
        if event.all_day and not calendar_service.all_day_events_block():
            return False
        return self.role(event) != "reminder"


def settings_for(session: Session) -> ScheduleSettings:
    saved = session.get(ScheduleSettings, 1)
    if saved:
        return saved
    # WORKDAY_* in .env still sets the starting point for anyone who configured it there.
    days = os.getenv("WORKDAYS")
    return ScheduleSettings(weekday_start=os.getenv("WORKDAY_START", "09:00"), weekday_end=os.getenv("WORKDAY_END", "21:00"),
                            weekends=not days or any(day.strip() in {"6", "7"} for day in days.split(",")),
                            daily_focus_minutes=int(os.getenv("PLAN_DAILY_FOCUS_MINUTES", "240") or 240))


def focus_projects(session: Session) -> list[Project]:
    return list(session.exec(select(Project).where(Project.priority == "main", Project.status.in_(["active", "blocked"]))).all())


def focus_on(projects: list[Project], day: date) -> list[Project]:
    return [project for project in projects if (not project.focus_from or project.focus_from <= day)
            and (not project.focus_until or project.focus_until >= day)]


def fixed_period(task: ProjectTask, zone: ZoneInfo) -> tuple[datetime, datetime] | None:
    if not task.due_date:
        return None
    try:
        clock = time.fromisoformat(task.start_time) if task.start_time else UNTIMED_FIXED_START
    except ValueError:
        clock = UNTIMED_FIXED_START
    start = datetime.combine(task.due_date, clock, zone)
    return start.astimezone(timezone.utc), (start + timedelta(minutes=task.estimate_minutes or DEFAULT_FIXED_MINUTES)).astimezone(timezone.utc)


class Availability:
    """Free time from now until `until`, using Marcus's hours, the calendar, fixed dates and any main focus."""

    def __init__(self, session: Session, now: datetime, until: date, classifier: Classifier | None = None):
        hours = calendar_service.working_hours()
        self.zone = ZoneInfo(hours["timezone"])
        self.now = now
        self.settings = settings_for(session)
        self.classifier = classifier or Classifier(session)
        self.focus = focus_projects(session)
        end = datetime.combine(until + timedelta(days=1), time.min, self.zone)
        self.events = list(session.exec(select(CalendarEvent).where(CalendarEvent.end_at >= now, CalendarEvent.start_at < end)).all())
        self.blocks = list(session.exec(select(ProposedBlock).where(ProposedBlock.status.in_(["proposed", "approved"]),
                                                                    ProposedBlock.end_at >= now, ProposedBlock.start_at < end)).all())
        self.busy = [(aware(row.start_at), aware(row.end_at)) for row in self.events if self.classifier.blocks_time(row)]
        self.busy += [(aware(row.start_at), aware(row.end_at)) for row in self.blocks]
        for task in session.exec(select(ProjectTask).where(ProjectTask.status != "done", ProjectTask.due_date.is_not(None))).all():
            period = fixed_period(task, self.zone) if is_fixed(task) else None
            if period:
                self.busy.append(period)

    def hours_on(self, day: date) -> tuple[datetime, datetime] | None:
        if any(project.focus_all_in for project in focus_on(self.focus, day)):
            return None
        weekend = day.isoweekday() >= 6
        if weekend and not self.settings.weekends:
            return None
        start, end = (self.settings.weekend_start, self.settings.weekend_end) if weekend else (self.settings.weekday_start, self.settings.weekday_end)
        return datetime.combine(day, time.fromisoformat(start), self.zone), datetime.combine(day, time.fromisoformat(end), self.zone)

    def daily_limit(self, day: date) -> timedelta:
        minutes = self.settings.daily_focus_minutes
        if focus_on(self.focus, day):
            minutes = min(minutes, self.settings.focus_period_minutes)
        return timedelta(minutes=minutes)

    def free_windows(self, day: date) -> list[tuple[datetime, datetime]]:
        hours = self.hours_on(day)
        if hours is None:
            return []
        start, end = max(hours[0], (self.now + timedelta(minutes=30)).astimezone(self.zone)), hours[1]
        if start >= end:
            return []
        windows, cursor = [], start
        for busy_start, busy_end in sorted(self.busy):
            busy_start, busy_end = busy_start.astimezone(self.zone) - BUFFER, busy_end.astimezone(self.zone) + BUFFER
            if busy_end <= cursor or busy_start >= end:
                continue
            if busy_start > cursor:
                windows.append((cursor, min(busy_start, end)))
            cursor = max(cursor, busy_end)
        if cursor < end:
            windows.append((cursor, end))
        return [(a, b) for a, b in windows if b - a >= MIN_BLOCK]

    def free_minutes(self, day: date) -> int:
        total = sum(((b - a) for a, b in self.free_windows(day)), timedelta())
        return int(min(total, self.daily_limit(day)).total_seconds() // 60)

    def free_hours(self, first: date, last: date) -> float:
        minutes, day = 0, first
        while day <= last:
            minutes += self.free_minutes(day)
            day += timedelta(days=1)
        return round(minutes / 60, 1)


def _words(text: str) -> set[str]:
    return set(re.findall(r"[\w'’]+", text.casefold()))


def bookings(availability: Availability, tasks: list[ProjectTask]) -> dict[int, dict]:
    """Time already on the calendar for each project, and which open tasks that time already covers."""
    classifier = availability.classifier
    open_by_project: dict[int, list[ProjectTask]] = {}
    for task in tasks:
        if not is_fixed(task):
            open_by_project.setdefault(task.project_id, []).append(task)
    result: dict[int, dict] = {}
    for event in sorted(availability.events, key=lambda row: aware(row.start_at)):
        project_id = classifier.project_id(event)
        if not project_id or event.all_day:
            continue
        row = result.setdefault(project_id, {"minutes": 0, "events": [], "covered": {}})
        row["minutes"] += int((aware(event.end_at) - aware(event.start_at)).total_seconds() // 60)
        row["events"].append(event)
        project = classifier.projects.get(project_id)
        extra = _words(event.title) - (_words(project.title) if project else set()) - SESSION_WORDS
        tasks_here = open_by_project.get(project_id, [])
        if extra:
            # A named session ("JetLance - Brigandine Model") covers the task it names.
            named = next((task for task in tasks_here if len(extra & _words(task.title)) >= min(2, len(extra))), None)
            if named:
                row["covered"].setdefault(named.id, event)
        else:
            # A plain session ("Bravado Score") is time for whatever is next on that project.
            upcoming = next((task for task in tasks_here if task.id not in row["covered"]), None)
            if upcoming:
                row["covered"][upcoming.id] = event
    return result


def housekeeping(session: Session, today: date) -> list[Project]:
    """Daily tidying: finished focus periods end and fixed dates that have passed tick themselves off."""
    adopt_written_dates(session)
    ended = []
    for project in session.exec(select(Project).where(Project.priority == "main", Project.focus_until < today)).all():
        project.priority = "high"
        session.add(project)
        ended.append(project)
    for task in session.exec(select(ProjectTask).where(ProjectTask.status.in_(["todo", "in_progress"]), ProjectTask.due_date < today)).all():
        if is_fixed(task):
            task.status = "done"
            session.add(task)
    session.commit()
    return ended


def calendars(session: Session) -> list[dict]:
    classifier = Classifier(session)
    names = sorted(set(session.exec(select(CalendarEvent.calendar_name)).all()) | set(classifier.saved))
    return [{"calendar_name": name, "role": classifier.role_of(name), "saved": name in classifier.saved,
             "project_id": classifier.saved[name].project_id if name in classifier.saved else None,
             "examples": list(dict.fromkeys(session.exec(select(CalendarEvent.title).where(CalendarEvent.calendar_name == name)
                                                         .order_by(CalendarEvent.start_at.desc()).limit(30)).all()))[:3]}
            for name in names if name]
