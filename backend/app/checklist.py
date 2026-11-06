"""What Starship still needs from Marcus: gaps in its information, worked out fresh from the data so a fixed gap disappears by itself."""
import json
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Callable

from sqlmodel import Session, delete, select

from . import calendar_service, crew_life, schedule, tools
from .models import (CalendarEvent, CalendarSyncStatus, ChecklistHold, Credit, FinancialProfile, Goal, Opportunity, OpportunitySource,
                     PastIncome, Project, ProposedBlock, PushSubscription, ScheduleSettings, UserProfile)

LATER_DAYS = 7
UNSYNCED_HOURS = 36
UNHEARD_DAYS = 30
FOCUS_LOOKAHEAD_DAYS = 14
EVENT_LOOKAHEAD_DAYS = 14
CLOSING_SOON_DAYS = 7
NEXT_TASKS = 5
MOST_LINKS = 6
SELF = ["self"]
OPEN_STAGES = ("new", "interested", "drafting")
CLOSED_STAGES = ("closed", "declined", "archived")
PROFILE_FIELDS = (("bio", "a short bio"), ("skills", "your skills"), ("portfolio_links", "portfolio links"), ("location", "your location"))


def _go(label: str, section: str, tab: str = "", project_id: int | None = None) -> dict:
    return {"label": label, "section": section, "tab": tab, "project_id": project_id}


def _plural(count: int, one: str, many: str | None = None) -> str:
    return f"{count} {one if count == 1 else many or one + 's'}"


def _names(names: list[str], limit: int = 3) -> str:
    shown = ", ".join(names[:limit])
    return f"{shown} and {len(names) - limit} more" if len(names) > limit else shown


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


class _Checks:
    """Collects the gaps, leaving out anything Marcus put off or said isn't needed."""

    def __init__(self, session: Session, today: date):
        self.today = today
        self.holds = {row.key: row for row in session.exec(select(ChecklistHold)).all()}
        self.items: list[dict] = []
        self.set_aside = 0

    def add(self, key: str, rank: int, members: list[str], build: Callable[[list[str]], dict], can_ignore: bool = True) -> None:
        """`members` are the things this gap is about. Saying "not needed" covers those ones, so a new one still gets asked about."""
        if not members:
            return
        hold = self.holds.get(key)
        ignored = set(json.loads(hold.ignored)) if hold else set()
        fresh = [member for member in members if member not in ignored]
        if not fresh:
            self.set_aside += 1
        elif hold and hold.later_until and hold.later_until > self.today:
            self.set_aside += 1
        else:
            self.items.append({"key": key, "rank": rank, "members": fresh, "can_ignore": can_ignore, "links": [], **build(fresh)})


def _calendar(session: Session, checks: _Checks, now: datetime) -> None:
    if not calendar_service.configured():
        checks.add("calendar-connect", 10, SELF, lambda _: {
            "title": "Your calendar isn't connected", "detail": "Without it, Starship can't see when you're free, so plans could clash.",
            "action": _go("Open calendar", "Work", "calendar")})
    else:
        state = session.get(CalendarSyncStatus, 1)
        if not state or now - _aware(state.synced_at) > timedelta(hours=UNSYNCED_HOURS):
            checks.add("calendar-sync", 10, SELF, lambda _: {
                "title": "Your calendar is out of date", "detail": "It hasn't synced in over a day, so free time and plans could be wrong.",
                "action": _go("Open calendar", "Work", "calendar")}, can_ignore=False)

    classifier = schedule.Classifier(session)
    names = [row["calendar_name"] for row in schedule.calendars(session) if not row["saved"]]
    checks.add("calendar-roles", 30, names, lambda fresh: {
        "title": f"{_plural(len(fresh), 'calendar')} still on Starship's guess",
        "detail": f"{_names(fresh)}. Confirm what each is for under Your calendars, so the right events block time and count towards projects.",
        "action": _go("Check calendars", "Settings", "system")})

    if session.get(ScheduleSettings, 1) is None:
        checks.add("creative-hours", 32, SELF, lambda _: {
            "title": "Confirm your creative hours", "detail": "Starship is using a starting guess for when you're willing to do creative work. Save your own under Your time.",
            "action": _go("Set hours", "Settings", "system")})

    events = session.exec(select(CalendarEvent).where(CalendarEvent.start_at >= now, CalendarEvent.start_at < now + timedelta(days=EVENT_LOOKAHEAD_DAYS),
                                                      CalendarEvent.all_day.is_(False)).order_by(CalendarEvent.start_at)).all()
    # Blocks Starship added itself, such as time for an application, already say what they're for.
    own_blocks = set(session.exec(select(ProposedBlock.external_uid).where(ProposedBlock.status == "approved", ProposedBlock.external_uid != "")).all())
    unlinked: dict[str, str] = {}
    for event in events:
        key = schedule.rule_key(event.title)
        if key and event.uid not in own_blocks and key not in classifier.rules and classifier.role(event) == "project" and not classifier.project_id(event):
            unlinked.setdefault(key, event.title)
    checks.add("event-links", 35, list(unlinked), lambda fresh: {
        "title": f"{_plural(len(fresh), 'upcoming event')} not linked to a project",
        "detail": f"{_names([unlinked[key] for key in fresh])}. Tap one in the calendar to link it, so its time counts towards the right project.",
        "action": _go("Open calendar", "Work", "calendar")})


def _projects(session: Session, checks: _Checks) -> None:
    today = checks.today
    active = list(session.exec(select(Project).where(Project.status.in_(["active", "blocked"]))).all())
    grouped = tools.tasks_by_project(session)
    untimed, undated, no_tasks, no_estimates, soon = defaultdict(list), defaultdict(list), [], {}, {}
    for project in active:
        tasks = [task for task in grouped.get(project.id, []) if task.status != "done"]
        if not tasks:
            no_tasks.append(project)
        for task in tasks:
            if schedule.is_fixed(task):
                if not task.due_date:
                    undated[project.id].append(task)
                elif task.due_date >= today:
                    if not task.start_time:
                        untimed[project.id].append(task)
                    if task.due_date <= today + timedelta(days=FOCUS_LOOKAHEAD_DAYS) and project.priority != "main":
                        soon[project.id] = project
        unestimated = [task for task in tasks if not schedule.is_fixed(task)][:NEXT_TASKS]
        if any(task.estimate_minutes is None for task in unestimated):
            no_estimates[project.id] = project
    by_id = {project.id: project for project in active}

    def link(project: Project) -> dict:
        return _go(project.title, "Work", "", project.id)

    def project_item(fresh: list[str], title: str, detail: str, label: str) -> dict:
        rows = [by_id[int(member)] for member in fresh]
        return {"title": title, "detail": detail, "action": _go(label, "Work", "", rows[0].id), "links": [link(row) for row in rows[:MOST_LINKS]] if len(rows) > 1 else []}

    checks.add("show-dates", 11, [str(key) for key in undated], lambda fresh: project_item(
        fresh, f"{_plural(sum(len(undated[int(m)]) for m in fresh), 'booked date')} with no date",
        f"{_names([by_id[int(m)].title for m in fresh])}. Starship can't keep this time clear until it knows the day.", "Add dates"))
    checks.add("show-times", 12, [str(key) for key in untimed], lambda fresh: project_item(
        fresh, f"{_plural(sum(len(untimed[int(m)]) for m in fresh), 'show or booked date')} with no start time",
        f"{_names([by_id[int(m)].title for m in fresh])}. Until you add times, Starship assumes each runs 5pm to 9pm.", "Add times"))
    checks.add("focus-end", 14, [str(p.id) for p in active if p.priority == "main" and not p.focus_until], lambda fresh: project_item(
        fresh, f"{_names([by_id[int(m)].title for m in fresh])}: main focus has no end date",
        "Everything else stays limited until you set when it ends.", "Set end date"))
    checks.add("focus-suggest", 16, [str(key) for key in soon], lambda fresh: project_item(
        fresh, f"Make {_names([by_id[int(m)].title for m in fresh])} your main focus?",
        "Booked dates are coming up. As main focus, other work is limited to your spare time until the end date you set.", "Open project"))
    checks.add("project-tasks", 45, [str(p.id) for p in no_tasks], lambda fresh: project_item(
        fresh, f"{_plural(len(fresh), 'project')} with no tasks",
        f"{_names([by_id[int(m)].title for m in fresh])}. The crew can't suggest a next step or plan time until there's a task.", "Add tasks"))
    checks.add("task-estimates", 80, [str(key) for key in no_estimates], lambda fresh: project_item(
        fresh, f"{_plural(len(fresh), 'project')} with next tasks missing time estimates",
        f"{_names([by_id[int(m)].title for m in fresh])}. Estimates help Starship work out how much fits in your week.", "Add estimates"))


def _opportunities(session: Session, checks: _Checks, now: datetime) -> None:
    rows = list(session.exec(select(Opportunity)).all())
    new = [row for row in rows if row.pipeline_stage == "new"]
    by_id = {row.id: row for row in rows}

    def review(fresh: list[str]) -> dict:
        items = [by_id[int(member)] for member in fresh]
        closing = sorted((row for row in items if row.deadline and row.deadline <= checks.today + timedelta(days=CLOSING_SOON_DAYS)), key=lambda row: row.deadline)
        return {"title": f"{_plural(len(items), 'opportunity', 'opportunities')} to review",
                "detail": f"{_plural(len(closing), 'closes', 'close')} within a week: {_names([row.title for row in closing], 2)}." if closing
                else "Decide: Interested or Not this time, so the crew knows what to focus on.",
                "action": _go("Review", "Opportunities", "view:decide")}
    checks.add("opportunity-review", 25, [str(row.id) for row in new], review, can_ignore=False)

    unheard = [row for row in rows if row.pipeline_stage in {"applied", "follow_up"} and now - _aware(row.updated_at) > timedelta(days=UNHEARD_DAYS)]
    checks.add("opportunity-results", 40, [str(row.id) for row in unheard], lambda fresh: {
        "title": f"{_plural(len(fresh), 'application')} with no result yet",
        "detail": f"{_names([by_id[int(m)].title for m in fresh], 2)}. Recording how it went helps the crew score similar opportunities.",
        "action": _go("Record results", "Opportunities", "view:waiting")})

    undated = [row for row in rows if row.pipeline_stage in OPEN_STAGES and not row.deadline and not row.event_date]
    checks.add("opportunity-dates", 75, [str(row.id) for row in undated], lambda fresh: {
        "title": f"{_plural(len(fresh), 'opportunity', 'opportunities')} with no closing date",
        "detail": f"{_names([by_id[int(m)].title for m in fresh], 2)}. Without a date, Starship can't warn you or close it when it passes.",
        "action": _go("Open opportunities", "Opportunities", "view:all")})

    titles = defaultdict(list)
    for row in rows:
        if row.pipeline_stage not in CLOSED_STAGES:
            titles[schedule.rule_key(row.title)].append(row)
    doubles = {key: group for key, group in titles.items() if key and len(group) > 1}
    checks.add("opportunity-doubles", 78, list(doubles), lambda fresh: {
        "title": f"{_plural(len(fresh), 'opportunity appears', 'opportunities appear')} twice",
        "detail": f"{_names([doubles[key][0].title for key in fresh], 2)}. Use the merge button in the list.",
        "action": _go("Merge", "Opportunities", "view:all")})

    enabled = [row for row in session.exec(select(OpportunitySource)).all() if row.enabled]
    if not enabled:
        checks.add("source-none", 65, SELF, lambda _: {
            "title": "No opportunity sources switched on", "detail": "Starship won't find anything new until at least one is on.",
            "action": _go("Open sources", "Opportunities", "sources")})
    failing = {str(row.id): row.name for row in enabled if row.last_error and row.consecutive_errors >= 2}
    checks.add("source-errors", 66, list(failing), lambda fresh: {
        "title": f"{_plural(len(fresh), 'source')} can't be read",
        "detail": f"{_names([failing[m] for m in fresh])}. Fix the link or switch it off. Some sites block reading, so these may need checking by hand.",
        "action": _go("Open sources", "Opportunities", "sources")})


def _details(session: Session, checks: _Checks) -> None:
    profile = session.get(UserProfile, 1)
    missing = [key for key, _ in PROFILE_FIELDS if not profile or not getattr(profile, key).strip()]
    labels = dict(PROFILE_FIELDS)
    checks.add("profile", 50, missing, lambda fresh: {
        "title": "Your pitch profile is missing details", "detail": f"Add {_names([labels[key] for key in fresh], 4)}. Applications and scoring draw on these.",
        "action": _go("Fill in profile", "Opportunities", "profile")})
    if not session.exec(select(Credit.id).limit(1)).first():
        checks.add("credits", 52, SELF, lambda _: {
            "title": "No credits added yet", "detail": "Paste a rough list of past work. Pitches and applications can then use your real experience.",
            "action": _go("Add credits", "Opportunities", "credits")})

    financial = session.get(FinancialProfile, 1)
    if not financial or not financial.replacement_income_target:
        checks.add("income-target", 55, SELF, lambda _: {
            "title": "Set your income target", "detail": "The monthly creative income you'd need before leaving the day job. The Path page measures everything against it.",
            "action": _go("Open Path", "Work", "path")})
    if not financial or not financial.leave_by:
        checks.add("leave-date", 56, SELF, lambda _: {
            "title": "Choose a date to leave the day job", "detail": "Even a rough date lets Starship tell you whether you're on pace.",
            "action": _go("Open Path", "Work", "path")})
    if not financial or not financial.monthly_expenses:
        checks.add("expenses", 57, SELF, lambda _: {
            "title": "Add your monthly living costs", "detail": "These show how far your creative income would stretch.",
            "action": _go("Open Money", "Work", "money")})
    if not session.exec(select(PastIncome.month).limit(1)).first():
        checks.add("past-income", 58, SELF, lambda _: {
            "title": "Add your last 12 months of creative income", "detail": "The forecast is working from very little history without it.",
            "action": _go("Open Path", "Work", "path")})
    active = session.exec(select(Project).where(Project.status.in_(["active", "blocked"]))).all()
    if active and not any(project.expected_income_cents for project in active):
        checks.add("project-income", 59, SELF, lambda _: {
            "title": "No project has an expected income", "detail": "Add what your projects could earn, in each project's details, so the forecast can include them.",
            "action": _go("Open projects", "Work", "projects")})
    if not session.exec(select(Goal.id).where(Goal.status == "active").limit(1)).first():
        checks.add("goals", 60, SELF, lambda _: {
            "title": "No goals set", "detail": "Goals let the crew connect your projects and income to where you're heading.",
            "action": _go("Add a goal", "Work", "goals")})
    if not session.exec(select(PushSubscription.id).limit(1)).first():
        checks.add("notifications", 70, SELF, lambda _: {
            "title": "Notifications aren't on for any device", "detail": "Crew check-ins and closing-date reminders can't reach you outside the app.",
            "action": _go("Turn on", "Settings", "notifications")})


def _build(session: Session, now: datetime, today: date) -> _Checks:
    checks = _Checks(session, today)
    _calendar(session, checks, now)
    _projects(session, checks)
    _opportunities(session, checks, now)
    _details(session, checks)
    checks.items.sort(key=lambda item: item["rank"])
    return checks


def summary(session: Session, now: datetime | None = None) -> dict:
    checks = _build(session, now or datetime.now(timezone.utc), crew_life.local_today(session))
    return {"items": checks.items, "set_aside": checks.set_aside}


def _hold(session: Session, key: str) -> ChecklistHold:
    return session.get(ChecklistHold, key) or ChecklistHold(key=key)


def later(session: Session, key: str) -> dict:
    hold = _hold(session, key)
    hold.later_until = crew_life.local_today(session) + timedelta(days=LATER_DAYS)
    session.add(hold)
    session.commit()
    return summary(session)


def not_needed(session: Session, key: str) -> dict:
    """Remember exactly what was waved away, so only something new brings this back."""
    item = next((row for row in summary(session)["items"] if row["key"] == key), None)
    if item is None or not item["can_ignore"]:
        raise ValueError("That can't be set aside permanently.")
    hold = _hold(session, key)
    hold.ignored = json.dumps(sorted(set(json.loads(hold.ignored)) | set(item["members"])))
    session.add(hold)
    session.commit()
    return summary(session)


def bring_back(session: Session) -> dict:
    session.exec(delete(ChecklistHold))
    session.commit()
    return summary(session)
