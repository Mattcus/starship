"""Database models for the first Flammington Ship release."""
from datetime import datetime, date, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


class Placed(SQLModel):
    """Shared Starship 2.0 fields: which room a record lives in, its track, and who owns it.

    An empty room means "not placed yet": rooms.place() derives it with the data-model §4 rules.
    """
    room: str = Field(default="", index=True)
    track: str = "life"  # day_job, creative or life
    owner: str = "marcus"
    sharing: str = "private"  # private or shared:<person>


class Project(Placed, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    title: str = Field(index=True, min_length=1, max_length=160)
    description: str = ""
    type: str = "finite"
    work_type: str = "unspecified"
    category: str = "General"
    status: str = Field(default="idea", index=True)
    progress: int = 0
    deadline: Optional[date] = None
    cadence: str = ""
    priority: str = "medium"
    tags: str = ""
    notes: str = ""
    deadline_status: str = "unknown"
    scope_status: str = "unknown"
    goal_id: Optional[int] = Field(default=None, foreign_key="goal.id", index=True)
    # priority "main" means this project takes most of Marcus's time between these dates.
    focus_from: Optional[date] = None
    focus_until: Optional[date] = None
    focus_all_in: bool = False  # True for a holiday or shoot: nothing else gets suggested during it.
    expected_income_cents: Optional[int] = None
    expected_income_on: Optional[date] = None
    income_repeats_monthly: bool = False
    # Every project is a quest. Quests can sit inside other quests, and active ones set the objective on Today.
    parent_id: Optional[int] = Field(default=None, foreign_key="project.id", index=True)
    quest_type: str = "side"  # main or side
    quest_active: bool = False
    # The day job: its missions come up during work hours, and it never competes with creative work for the objective.
    is_day_job: bool = False
    pinned_task_id: Optional[int] = None  # A mission Marcus chose as this quest's objective.
    target_cents: Optional[int] = None
    target_period: str = "total"  # total or monthly
    # Phase 2 slice G: how this work is paid. "" = not paid (or, on a mission, paid as its project is), hourly, fixed or commission.
    paid_kind: str = ""
    rate_cents: Optional[int] = None  # hourly rate
    fee_cents: Optional[int] = None  # fixed fee or commission fee
    stream_id: Optional[int] = None  # the income stream it pays into (a plain id: income streams already point at projects)
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    source: str = "manual"  # manual, crew:<name>, import:<name>, calendar, health, rule:<id>


class Goal(Placed, table=True):
    """A life or career outcome that projects, income and check-ins roll up to."""
    id: Optional[int] = Field(default=None, primary_key=True)
    title: str = Field(min_length=1, max_length=200)
    area: str = Field(default="career", index=True)
    why: str = ""
    target_date: Optional[date] = None
    metric_label: str = ""
    target_value: Optional[float] = None
    current_value: Optional[float] = None
    # manual, monthly_income (3-month average of received income) or projects_shipped
    tracks: str = "manual"
    status: str = Field(default="active", index=True)
    quest_id: Optional[int] = None  # The main quest this goal became.
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "manual"  # manual, crew:<name>, import:<name>, calendar, health, rule:<id>


class Commitment(Placed, table=True):
    """Something Marcus said he would do on a given day, for crew accountability."""
    id: Optional[int] = Field(default=None, primary_key=True)
    title: str = Field(min_length=1, max_length=240)
    for_date: date = Field(index=True)
    status: str = Field(default="open", index=True)
    crew_member_id: Optional[int] = Field(default=None, foreign_key="crewmember.id", index=True)
    project_id: Optional[int] = Field(default=None, foreign_key="project.id", index=True)
    task_id: Optional[int] = Field(default=None, foreign_key="projecttask.id")
    note: str = ""
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "manual"  # manual, crew:<name>, import:<name>, calendar, health, rule:<id>


class Invoice(Placed, table=True):
    """Money that is owed or expected, separate from payments actually received."""
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id", index=True)
    title: str = Field(min_length=1, max_length=200)
    amount_cents: int = Field(gt=0)
    currency: str = "AUD"
    issued_on: Optional[date] = None
    due_on: Optional[date] = Field(default=None, index=True)
    status: str = Field(default="sent", index=True)
    paid_income_id: Optional[int] = Field(default=None, foreign_key="receivedincome.id")
    note: str = ""
    # Phase 2 slice F: which income stream it belongs to, the phone's id for an offline add, and the last chase.
    stream_id: Optional[int] = Field(default=None, foreign_key="incomestream.id", index=True)
    client_id: str = Field(default="", index=True)
    chased_on: Optional[date] = None
    kind: str = ""  # Phase 2 slice G: "" (typed), hours (drafted from logged hours) or milestone (a commission's payment step)
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "manual"  # manual, crew:<name>, import:<name>, calendar, health, rule:<id>


class ProjectTask(Placed, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id", index=True)
    title: str = Field(min_length=1, max_length=240)
    section: str = ""
    description: str = ""
    status: str = Field(default="todo", index=True)
    estimate_minutes: Optional[int] = None
    due_date: Optional[date] = None
    # Tasks are missions. "fixed" is a show, shoot or other booked date: it happens at a time and is never planned as work.
    # "ongoing" is work done in sessions until Marcus calls it finished, like writing a score.
    # Left empty, schedule.is_fixed infers a booked date from the title; otherwise it's a one-off.
    kind: str = ""
    start_time: str = ""
    logged_minutes: int = 0
    last_session_on: Optional[date] = None
    source: str = "user"
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    # Marcus's own order within the project (0 = never reordered: falls back to the order they were added).
    position: int = 0
    client_id: str = ""  # the phone's id for a mission added offline, so a resend is saved once
    # Phase 2 slice G: how this work is paid. "" = not paid (or, on a mission, paid as its project is), hourly, fixed or commission.
    paid_kind: str = ""
    rate_cents: Optional[int] = None  # hourly rate
    fee_cents: Optional[int] = None  # fixed fee or commission fee
    stream_id: Optional[int] = None  # the income stream it pays into (a plain id: income streams already point at projects)


class MissionStep(SQLModel, table=True):
    """A checklist item inside a mission."""
    id: Optional[int] = Field(default=None, primary_key=True)
    task_id: int = Field(foreign_key="projecttask.id", index=True)
    title: str = Field(min_length=1, max_length=240)
    done: bool = False
    position: int = 0
    created_at: datetime = Field(default_factory=now_utc)
    client_id: str = ""


class Contact(Placed, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True, min_length=1, max_length=160)
    organisation: str = ""
    field: str = ""
    role: str = ""
    contact_type: str = "other"
    email: str = ""
    links: str = "[]"
    notes: str = ""
    last_contacted: Optional[datetime] = None
    relationship_status: str = "new"
    client_id: str = Field(default="", index=True)  # the phone's id (or "apple:<id>" for one brought in from Contacts), so it's saved once
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "manual"  # manual, crew:<name>, import:<name>, calendar, health, rule:<id>


class Opportunity(Placed, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    opportunity_type: str = "other"
    title: str = Field(index=True, min_length=1, max_length=240)
    source_url: str = ""
    description: str = ""
    deadline: Optional[date] = None
    event_date: Optional[date] = None
    event_start_at: Optional[datetime] = None
    event_end_at: Optional[datetime] = None
    fit_score: Optional[int] = None
    opportunity_fit_score: Optional[int] = None
    fit_rationale: str = ""
    pipeline_stage: str = Field(default="new", index=True)
    contact_id: Optional[int] = Field(default=None, foreign_key="contact.id", index=True)
    project_id: Optional[int] = Field(default=None, foreign_key="project.id", index=True)
    pitch_draft: str = ""
    cover_letter_draft: str = ""
    notes: str = ""
    category: str = ""
    geographic_scope: str = ""
    remote_eligibility: str = "unknown"
    organisation: str = ""
    compensation: str = ""
    eligibility_status: str = "unknown"
    estimated_effort_hours: Optional[float] = None
    estimated_expenses: str = ""
    confidence: int = 0
    action_priority_score: int = 0
    recommended_next_action: str = ""
    supporting_evidence: str = ""
    score_dimensions: str = "{}"
    first_seen_at: datetime = Field(default_factory=now_utc)
    last_verified_at: Optional[datetime] = None
    source_id: Optional[int] = Field(default=None, foreign_key="opportunitysource.id", index=True)
    canonical_url: str = Field(default="", index=True)
    source_content_hash: str = ""
    matched_projects: str = "[]"
    recommendation_feedback: str = ""
    recommended_by: str = ""
    # Why it was closed: deadline_passed, not_available, won, rejected, no_reply, withdrawn.
    closed_reason: str = ""
    stage_before_close: str = ""
    auto_close_off: bool = False
    revisit_on: Optional[date] = None
    outcome_on: Optional[date] = None
    outcome_note: str = ""
    outcome_value_cents: Optional[int] = None
    expected_value_cents: Optional[int] = None
    application_pack: str = ""
    task_id: Optional[int] = None  # The mission made when Marcus activated it.
    client_id: str = Field(default="", index=True)  # the phone's id for one Marcus added offline, so a resend is saved once
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "manual"  # manual, crew:<name>, import:<name>, calendar, health, rule:<id>


class Credit(SQLModel, table=True):
    """A past job or credit, whether or not it was ever a Starship project."""
    id: Optional[int] = Field(default=None, primary_key=True)
    title: str = Field(min_length=1, max_length=240)
    role: str = ""
    kind: str = "other"
    organisation: str = ""
    year: Optional[int] = Field(default=None, index=True)
    link: str = ""
    notes: str = ""
    paid_cents: Optional[int] = None
    use_in_pitches: bool = True
    project_id: Optional[int] = Field(default=None, foreign_key="project.id")
    client_id: str = Field(default="", index=True)  # the phone's id, so a resent offline add is saved once
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)


class PastIncome(SQLModel, table=True):
    """Creative income from before Starship tracked it, entered as a monthly total."""
    id: Optional[int] = Field(default=None, primary_key=True)
    month: str = Field(unique=True, index=True)  # YYYY-MM
    amount_cents: int = 0


class UserProfile(SQLModel, table=True):
    id: Optional[int] = Field(default=1, primary_key=True)
    name: str = ""
    bio: str = ""
    skills: str = ""
    portfolio_links: str = ""
    tone_preferences: str = "Warm, concise, confident, and specific."
    location: str = ""
    geographic_preferences: str = ""
    professional_priorities: str = "Financial freedom, flexible hours, a healthy work-life balance, and a sustainable creative career."
    flexibility_preferences: str = "Protect health and control over time. Prestige alone is not a reason to recommend an opportunity."
    scoring_weights: str = '{"financial":25,"flexibility":20,"skills":20,"strategic":15,"feasibility":10,"efficiency":10}'
    updated_at: datetime = Field(default_factory=now_utc)


class ProactiveReview(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    source_key: str = Field(unique=True, index=True)
    crew_member_id: int = Field(foreign_key="crewmember.id", index=True)
    result: str = "no_message"
    created_at: datetime = Field(default_factory=now_utc)


class OpportunitySource(SQLModel, table=True):
    """A configurable public source monitored for relevant opportunities."""
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True, min_length=1, max_length=200)
    canonical_url: str = Field(unique=True, index=True)
    category: str = "general"
    subcategory: str = ""
    geographic_scope: str = "Australia"
    opportunity_types: str = "[]"
    priority: int = 3
    collection_method: str = "page"
    feed_url: str = ""
    api_url: str = ""
    search_query: str = ""
    auth_requirement: str = "none"
    polling_interval_hours: int = 24
    keywords: str = "[]"
    project_tags: str = "[]"
    matching_rules: str = ""
    enabled: bool = True
    verification_state: str = "unverified"
    reliability: int = 3
    confidence: int = 0
    last_checked_at: Optional[datetime] = None
    last_success_at: Optional[datetime] = None
    last_verified_url: str = ""
    last_verified_at: Optional[datetime] = None
    last_content_hash: str = ""
    last_changed_at: Optional[datetime] = None
    last_error: str = ""
    consecutive_errors: int = 0
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)


class OpportunityCandidate(SQLModel, table=True):
    """A source link already reviewed without creating a pipeline item."""
    id: Optional[int] = Field(default=None, primary_key=True)
    canonical_url: str = Field(unique=True, index=True)
    source_id: Optional[int] = Field(default=None, foreign_key="opportunitysource.id", index=True)
    content_hash: str = ""
    outcome: str = "not_opportunity"
    checked_at: datetime = Field(default_factory=now_utc)


class CrewMember(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True, min_length=1, max_length=100)
    role: str = "Crew member"
    personality: str = ""
    description: str = ""
    avatar: str = ""
    # Identity colour (#RRGGBB) used for this member's initial avatar everywhere.
    color: str = ""
    backend: str = "ollama"
    model_name: str = ""
    active: bool = True
    check_in_style: str = "balanced"
    check_in_frequency: str = "daily"
    quiet_hours: str = "22:00-08:00"
    permissions: str = "projects.read,projects.write,calendar.read,calendar.write"
    # Starship 2.0 seat on the ship, e.g. project_lead, and the room they live in.
    seat: str = ""
    home_room: str = ""
    roams: bool = False
    avatar_spec: str = "{}"  # JSON: vector bust customiser settings
    avatar_upload: str = ""
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)


class Memory(Placed, table=True):
    """Durable context imported from the legacy assistant or saved in Starship."""
    id: Optional[int] = Field(default=None, primary_key=True)
    category: str = Field(default="context", index=True)
    content: str
    importance: int = 2
    project_id: Optional[int] = Field(default=None, foreign_key="project.id", index=True)
    source_key: Optional[str] = Field(default=None, unique=True, index=True)
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "manual"  # manual, crew:<name>, import:<name>, calendar, health, rule:<id>


class ChatThread(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    member_id: int = Field(foreign_key="crewmember.id", index=True)
    title: str = "Crew conversation"
    last_read_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)


class ChatMessage(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    thread_id: int = Field(foreign_key="chatthread.id", index=True)
    role: str = Field(index=True)
    content: str
    provider: str = ""
    model_name: str = ""
    approval_action: str = ""
    approval_status: str = ""
    # chat, check_in, follow_up or handoff: crew-initiated messages are labelled.
    kind: str = "chat"
    created_at: datetime = Field(default_factory=now_utc, index=True)
    client_id: str = ""  # the phone's id for a message Marcus sent, so a resent one isn't answered twice


class CheckInFeedback(SQLModel, table=True):
    """Marcus tapped "Less of this" on a crew check-in; the crew steer away from messages like it."""
    id: Optional[int] = Field(default=None, primary_key=True)
    member_name: str = ""
    excerpt: str = ""
    created_at: datetime = Field(default_factory=now_utc, index=True)


class TeamChatMessage(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    role: str = Field(index=True)
    speaker: str = "The Crew"
    content: str
    provider: str = ""
    model_name: str = ""
    approval_action: str = ""
    approval_status: str = ""
    kind: str = "chat"
    created_at: datetime = Field(default_factory=now_utc, index=True)
    client_id: str = ""


class ClaudeUsage(SQLModel, table=True):
    """Metered record and conservative reservation for an optional deep review."""
    id: Optional[int] = Field(default=None, primary_key=True)
    member_name: str = ""
    reason: str = ""
    model_name: str = "claude-sonnet-5-5"
    status: str = Field(default="reserved", index=True)
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    reserved_usd: float = 0.0
    created_at: datetime = Field(default_factory=now_utc, index=True)


class Meeting(SQLModel, table=True):
    """A one-off or recurring AI crew meeting definition and latest transcript."""
    id: Optional[int] = Field(default=None, primary_key=True)
    title: str = Field(min_length=1, max_length=160)
    scheduled_at: datetime = Field(index=True)
    recurrence: str = "none"
    attendee_ids: str = "[]"
    status: str = Field(default="scheduled", index=True)
    transcript: str = "[]"
    summary: str = ""
    action_items: str = "[]"
    last_run_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=now_utc)


class CalendarEvent(Placed, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    external_key: str = Field(unique=True, index=True)
    uid: str = Field(index=True)
    calendar_url: str = ""
    calendar_name: str = ""
    calendar_color: str = ""
    title: str
    description: str = ""
    start_at: datetime = Field(index=True)
    end_at: datetime
    all_day: bool = False
    synced_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "calendar"


class CalendarRole(SQLModel, table=True):
    """What a calendar is for. Missing rows are guessed by schedule.guess_role."""
    calendar_name: str = Field(primary_key=True)
    role: str = "personal"  # project, day_job, personal or reminder
    project_id: Optional[int] = Field(default=None, foreign_key="project.id")
    dress_level: str = ""  # Wardrobe (Phase 3): casual, smart_casual, smart or formal for this calendar's events; "" = not set


class EventRule(SQLModel, table=True):
    """Marcus's choice for every event with this title: worth preparing for, and which project it serves."""
    id: Optional[int] = Field(default=None, primary_key=True)
    title_key: str = Field(unique=True, index=True)
    title: str = ""
    important: bool = False
    project_id: Optional[int] = Field(default=None, foreign_key="project.id")
    dress_level: str = ""  # Wardrobe (Phase 3): casual, smart_casual, smart or formal for events with this title; "" = not set


class ChecklistHold(SQLModel, table=True):
    """A prompt Marcus put off, or the specific things he said it needn't ask about."""
    key: str = Field(primary_key=True)
    later_until: Optional[date] = None
    ignored: str = "[]"


class ScheduleSettings(SQLModel, table=True):
    """When Marcus is willing to do creative work. The calendar decides what's actually free inside these hours."""
    id: Optional[int] = Field(default=1, primary_key=True)
    weekday_start: str = "09:00"
    weekday_end: str = "21:00"
    weekends: bool = True
    weekend_start: str = "09:00"
    weekend_end: str = "18:00"
    daily_focus_minutes: int = 240
    focus_period_minutes: int = 120  # The daily limit on other work while a project is the main focus.
    commute_minutes: int = 45  # Each way, on office days. The app treats this as train time.
    # Calendars Starship reads, as a JSON list of names, chosen in the app. Empty means backend/.env decides.
    read_calendars: str = ""


class CalendarSyncStatus(SQLModel, table=True):
    """Last successful sync, including the important empty-calendar case."""
    id: Optional[int] = Field(default=1, primary_key=True)
    synced_at: datetime = Field(default_factory=now_utc)
    calendar_name: str = ""
    event_count: int = 0


class ProposedBlock(Placed, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    title: str = Field(max_length=240)
    start_at: datetime = Field(index=True)
    end_at: datetime
    project_id: Optional[int] = Field(default=None, foreign_key="project.id", index=True)
    task_id: Optional[int] = None
    reason: str = ""
    status: str = Field(default="proposed", index=True)
    created_by: str = "user"
    plan_batch: str = Field(default="", index=True)
    external_uid: str = ""
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "manual"  # manual, crew:<name>, import:<name>, calendar, health, rule:<id>


class Nudge(Placed, table=True):
    """An in-app reminder or meeting result, optionally delivered by Web Push."""
    id: Optional[int] = Field(default=None, primary_key=True)
    title: str
    message: str
    kind: str = Field(default="reminder", index=True)
    crew_member_id: Optional[int] = Field(default=None, foreign_key="crewmember.id", index=True)
    status: str = Field(default="unread", index=True)
    source_key: Optional[str] = Field(default=None, unique=True, index=True)
    snoozed_until: Optional[datetime] = None
    push_sent_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=now_utc, index=True)
    tags: str = ""
    source: str = "manual"  # manual, crew:<name>, import:<name>, calendar, health, rule:<id>


class WeeklyReview(SQLModel, table=True):
    """The Friday reality check: goals and priorities set against the week's records."""
    id: Optional[int] = Field(default=None, primary_key=True)
    week_key: str = Field(unique=True, index=True)
    content: str = "{}"
    created_at: datetime = Field(default_factory=now_utc)


class DailyBriefing(SQLModel, table=True):
    """Saved daily command summary, retained as a browsable archive."""
    id: Optional[int] = Field(default=None, primary_key=True)
    date_key: str = Field(unique=True, index=True)
    timezone: str = "Australia/Melbourne"
    content: str = "{}"
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)


class PushSubscription(SQLModel, table=True):
    """Browser push endpoint and encryption keys for one installed device."""
    id: Optional[int] = Field(default=None, primary_key=True)
    endpoint: str = Field(unique=True, index=True)
    subscription_json: str
    created_at: datetime = Field(default_factory=now_utc)


class NotificationSettings(SQLModel, table=True):
    """Single-user notification limits and server-side Web Push key material."""
    id: Optional[int] = Field(default=1, primary_key=True)
    enabled: bool = True
    quiet_hours: str = "22:00-08:00"
    timezone: str = "Australia/Melbourne"
    max_per_day: int = 8
    team_chat_last_read_at: Optional[datetime] = None
    chat_model: str = "claude"
    capture_token_hash: str = ""
    widget_token_hash: str = ""
    widget_last_used_at: Optional[datetime] = None
    vapid_private_key: str = ""
    vapid_public_key: str = ""


class FinancialProfile(SQLModel, table=True):
    """User-entered transition targets; never inferred from private records."""
    id: Optional[int] = Field(default=1, primary_key=True)
    current_monthly_income: Optional[float] = None
    creative_monthly_income: Optional[float] = None
    monthly_expenses: Optional[float] = None
    replacement_income_target: Optional[float] = None
    desired_employment_fraction: Optional[float] = None
    leave_by: Optional[date] = None
    pace_start_cents: Optional[int] = None
    pace_start_on: Optional[date] = None
    tax_set_aside_percent: Optional[float] = None  # Phase 2 slice F: share of outside income to put aside for tax
    savings_cents: Optional[int] = None  # Phase 2 slice G: savings Marcus enters, for the runway meter
    freedom_hits: str = ""  # Phase 2 slice G: JSON {"25": "2026-12-06", ...}, when each freedom milestone was first reached
    updated_at: datetime = Field(default_factory=now_utc)


class ReceivedIncome(Placed, table=True):
    """A dated payment actually received and linked to one creative project."""
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id", index=True)
    amount_cents: int = Field(gt=0)
    currency: str = "AUD"
    received_on: date = Field(index=True)
    receipt_type: str = "payment"
    note: str = ""
    created_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "manual"  # manual, crew:<name>, import:<name>, calendar, health, rule:<id>
    # Phase 2 slice F: the income stream it came from, and the phone's id for an offline add.
    stream_id: Optional[int] = Field(default=None, foreign_key="incomestream.id", index=True)
    client_id: str = Field(default="", index=True)


class Room(SQLModel, table=True):
    """One room on the carousel. Rooms are data, not code (decision D8)."""
    key: str = Field(primary_key=True)
    name: str
    position: int = Field(default=0, index=True)
    state: str = "on"  # on, dimmed or off. The Bridge is always on.
    crew_seat: Optional[str] = None
    crew_member_id: Optional[int] = Field(default=None, foreign_key="crewmember.id")
    theme: str = "{}"  # JSON: colours and art set for the diorama
    modules: str = "[]"  # JSON: ordered module ids shown inside the room
    setup_status: str = "not_started"  # not_started, in_progress or done
    glance: str = "{}"  # JSON: cached quick-glance line, written by rules
    updated_at: datetime = Field(default_factory=now_utc)


class Device(SQLModel, table=True):
    """A paired phone (decision D6). Only a hash of its token is kept."""
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(default="iPhone", max_length=120)
    token_hash: str = Field(unique=True, index=True)
    created_at: datetime = Field(default_factory=now_utc)
    last_seen_at: Optional[datetime] = None
    revoked: bool = False


class DayOverride(SQLModel, table=True):
    """Marcus's one-tap word on what kind of day it is. It wins over the calendar for that date."""
    date_key: str = Field(primary_key=True)  # YYYY-MM-DD, Melbourne time
    day_type: str  # day_off, low_energy, sick, family or deep_work
    set_at: datetime = Field(default_factory=now_utc)
    source: str = "marcus"


class InboxItem(Placed, table=True):
    """Anything Marcus types into quick capture. Rules guess a room; he can sort it or tick it off."""
    id: Optional[int] = Field(default=None, primary_key=True)
    text: str = Field(min_length=1, max_length=2000)
    status: str = Field(default="open", index=True)  # open, done or filed
    project_id: Optional[int] = Field(default=None, foreign_key="project.id")
    task_id: Optional[int] = Field(default=None, foreign_key="projecttask.id")  # set when it became a mission
    client_id: str = Field(default="", index=True)  # the phone's id for it, so a resent offline capture isn't saved twice
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "capture"


class SuggestionFeedback(SQLModel, table=True):
    """How Marcus answered a Bridge suggestion, so similar ones rise or sink next time."""
    id: Optional[int] = Field(default=None, primary_key=True)
    key: str = Field(index=True)
    kind: str = Field(index=True)  # mission, day_job, commitment, inbox, warning, ...
    response: str  # done, later, skip or not_relevant
    day_type: str = ""  # the kind of day it was answered on (catch-up A), so "not relevant" can be about that kind of day
    created_at: datetime = Field(default_factory=now_utc)


class SuggestionMute(SQLModel, table=True):
    """A kind of Bridge suggestion quietened on a kind of day: three "not relevant" in a row there (catch-up A).
    Bringing it back sets active to False; only "not relevant" answers after that count towards quietening it again."""
    key: str = Field(primary_key=True)  # "<kind>:<day_type>"
    kind: str = Field(index=True)
    day_type: str = ""
    active: bool = True
    updated_at: datetime = Field(default_factory=now_utc)


class Habit(Placed, table=True):
    """A simple repeating tick with a streak (Phase 1 slice F). Rules decide when it's due; no AI."""
    id: Optional[int] = Field(default=None, primary_key=True)
    title: str = Field(min_length=1, max_length=160)
    cadence: str = "daily"  # daily, weekdays or x_per_week:N
    time_segment: str = "any"  # morning, midday, evening, wind_down or any
    streak: int = 0
    best_streak: int = 0
    last_done_on: Optional[date] = None
    active: bool = Field(default=True, index=True)
    position: int = 0
    client_id: str = Field(default="", index=True)  # the phone's id, so a resent offline add is saved once
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class HabitCheck(SQLModel, table=True):
    """One day a habit was done. At most one per habit per day."""
    id: Optional[int] = Field(default=None, primary_key=True)
    habit_id: int = Field(foreign_key="habit.id", index=True)
    done_on: date = Field(index=True)
    created_at: datetime = Field(default_factory=now_utc)


class Routine(Placed, table=True):
    """A timed list of steps, like a morning or wind-down routine (Phase 1 slice F)."""
    id: Optional[int] = Field(default=None, primary_key=True)
    title: str = Field(min_length=1, max_length=160)
    cadence: str = "daily"
    time_segment: str = "morning"
    steps: str = "[]"  # JSON list of {"title", "minutes"}, in order
    streak: int = 0
    best_streak: int = 0
    last_done_on: Optional[date] = None
    active: bool = Field(default=True, index=True)
    position: int = 0
    client_id: str = Field(default="", index=True)
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class RoutineRun(SQLModel, table=True):
    """One day a routine was finished, and how long it took."""
    id: Optional[int] = Field(default=None, primary_key=True)
    routine_id: int = Field(foreign_key="routine.id", index=True)
    done_on: date = Field(index=True)
    minutes: Optional[int] = None
    created_at: datetime = Field(default_factory=now_utc)


class ContentChannel(Placed, table=True):
    """Where Marcus posts (Phase 2, slice E). Set up in the Comms room; removing one hides it so its posts keep their history."""
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(min_length=1, max_length=80)
    kind: str = "social"  # social, video, blog, newsletter or other
    side: str = "personal"  # personal or business (Flammington Studios)
    link: str = ""
    cadence: str = ""  # "" (no target), daily, three_weekly, twice_weekly, weekly, fortnightly or monthly
    status: str = Field(default="active", index=True)  # active, paused or removed (hidden, never deleted)
    position: int = 0
    client_id: str = Field(default="", index=True)  # the phone's id, so a resent offline add is saved once
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class ContentPost(Placed, table=True):
    """One idea or post on the content calendar. Without a channel it waits in the ideas inbox.

    One idea planned for several channels becomes one post per channel, sharing a group_id. The app never posts:
    Marcus posts outside it and ticks it as posted.
    """
    id: Optional[int] = Field(default=None, primary_key=True)
    title: str = Field(min_length=1, max_length=200)
    notes: str = ""
    caption: str = ""  # Marcus's caption, or Clara's draft for him to edit
    status: str = Field(default="idea", index=True)  # idea, drafting, ready, posted or dismissed
    side: str = "personal"  # personal or business
    channel_id: Optional[int] = Field(default=None, foreign_key="contentchannel.id", index=True)
    group_id: Optional[int] = Field(default=None, index=True)  # the post it was planned from, shared by its siblings
    planned_on: Optional[date] = Field(default=None, index=True)
    posted_on: Optional[date] = None
    post_url: str = ""
    origin: str = ""  # typed, project:<id>, mission:<id>, inbox:<id> or crew:<name>
    client_id: str = Field(default="", index=True)
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class IncomeStream(Placed, table=True):
    """Where money comes from (Phase 2, slice F): the Day Job, hourly work, freelance, the studio, game and creative earnings.

    Amounts start empty ("not set yet") and are Marcus's to fill in. Removing one hides it; its payments keep their history.
    `project_id` is the stream's home project: payments and invoices with no project of their own are kept against it.
    """
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(min_length=1, max_length=80)
    kind: str = "other"  # salary, hourly, commission or other
    expected_monthly_cents: Optional[int] = None  # None: not set yet
    rate_cents: Optional[int] = None  # hourly rate, for hourly streams
    project_id: Optional[int] = Field(default=None, foreign_key="project.id")
    note: str = ""
    status: str = Field(default="active", index=True)  # active, paused or removed (hidden, never deleted)
    position: int = 0
    client_id: str = Field(default="", index=True)
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"



class WorkLog(Placed, table=True):
    """Time on paid work (Phase 2, slice G): a timer run or hours added afterwards.

    A running timer has `started_at` and no `ended_at`. `rate_cents` is the hourly rate when the time was logged,
    so a later rate change never rewrites what's owed. `invoice_id` is set once the hours are on an invoice draft.
    """
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id", index=True)
    task_id: Optional[int] = Field(default=None, foreign_key="projecttask.id", index=True)
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    minutes: int = 0
    worked_on: date = Field(index=True)
    rate_cents: Optional[int] = None
    note: str = ""
    invoice_id: Optional[int] = Field(default=None, foreign_key="invoice.id", index=True)
    client_id: str = Field(default="", index=True)
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class WardrobeItem(Placed, table=True):
    """One piece of clothing in the Wardrobe (Phase 3, slice A).

    Tags are what the outfit engine reads. `tag_state` is needs_tags (not enough to use yet), suggested (the Stylist
    filled them in, waiting for Marcus) or confirmed (Marcus filled them in or accepted them). Removing an item hides
    it (status "removed"); its wear history stays. Lists (colours, seasons) are stored as JSON text.
    """
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(default="", max_length=120)
    photo: str = ""  # file name under the media folder; never a path from the phone
    layer: str = Field(default="", index=True)  # top, bottom, one_piece, outer, shoes or accessory
    category: str = ""  # t_shirt, jeans, sneakers …
    colours: str = "[]"
    warmth: Optional[int] = None  # 1 light … 5 heavy
    formality: Optional[int] = None  # 1 lounge … 5 formal
    rain_ok: bool = False
    seasons: str = "[]"  # summer, autumn, winter, spring; empty means any season
    comfort: Optional[int] = None  # 1 … 5
    favourite: bool = False
    status: str = Field(default="available", index=True)  # available, wash, lent, repair or removed (hidden, never deleted)
    tag_state: str = Field(default="needs_tags", index=True)
    notes: str = ""
    client_id: str = Field(default="", index=True)  # the phone's id, so a resent offline add is saved once
    ai_attempts: int = 0  # how many times the Stylist has tried to tag it from the photo (slice B; stops at 3)
    ai_source: str = ""  # which model suggested the tags, e.g. "claude" or "ollama:qwen3.5:9b"
    ai_tried_at: Optional[datetime] = None
    look: str = "{}"  # how it's drawn on his figure: only what differs from its kind's usual look (JSON)
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class WeatherCache(SQLModel, table=True):
    """The forecast the server fetched for one Melbourne day (Phase 3, slice C).

    One row per forecast day, replaced when a newer fetch arrives. `summary` is what screens and the outfit engine
    read (high, low, rain, wind, feels-like at the commutes); `hourly` keeps the hours so later rules can use them.
    Only Melbourne's rough location is ever sent; nothing about Marcus.
    """
    id: Optional[int] = Field(default=None, primary_key=True)
    forecast_date: str = Field(index=True)  # Melbourne date, YYYY-MM-DD
    source: str = "open-meteo"
    summary: str = "{}"
    hourly: str = "[]"
    fetched_at: datetime = Field(default_factory=now_utc, index=True)


class WearLog(SQLModel, table=True):
    """What Marcus wore on a day (Phase 3). The outfit engine ranks recently worn pieces lower. Never deleted."""
    id: Optional[int] = Field(default=None, primary_key=True)
    worn_on: str = Field(index=True)  # Melbourne date, YYYY-MM-DD
    item_ids: str = "[]"  # wardrobeitem ids, JSON
    outfit_id: Optional[int] = None  # a saved outfit, if it was one
    source: str = "pick"  # pick (the day's pick or an alternative), custom (changed in the customiser) or saved
    client_id: str = Field(default="", index=True)
    created_at: datetime = Field(default_factory=now_utc)


class Outfit(Placed, table=True):
    """An outfit Marcus saved and named (Phase 3, slice E). Offered first on days it fits. Removing hides it."""
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(default="", max_length=80)
    item_ids: str = "[]"  # wardrobeitem ids, JSON
    archived: bool = False
    client_id: str = Field(default="", index=True)
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class WishlistItem(Placed, table=True):
    """A piece Marcus wants (Phase 3, slice F): a name, a link and a note. No prices or buying.

    `status` is wanted, got (he bought it; kept for history) or removed (hidden, never deleted). `gap_key` is set when
    it came from one of the Wardrobe's gaps, so that gap shows as already on the wishlist.
    """
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(default="", max_length=120)
    link: str = ""
    note: str = ""
    gap_key: str = ""
    status: str = Field(default="wanted", index=True)
    client_id: str = Field(default="", index=True)
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class StyleRule(SQLModel, table=True):
    """One of the outfit engine's weights or preferences (Phase 3). Missing keys use the engine's defaults.

    Marcus can change these himself; the Stylist can only propose a change, which waits for his approval.
    """
    id: Optional[int] = Field(default=None, primary_key=True)
    key: str = Field(unique=True, index=True)
    value: str = "null"  # JSON
    set_by: str = "marcus"  # marcus, or the crew member whose approved proposal set it
    why: str = ""
    updated_at: datetime = Field(default_factory=now_utc)


class CalmPeriod(SQLModel, table=True):
    """Calm mode (Phase 4, slice A): the whole crew stays quiet until `until`. "End now" sets `ended_at`; rows are kept."""
    id: Optional[int] = Field(default=None, primary_key=True)
    kind: str = "hour"  # hour, tonight or day
    started_at: datetime = Field(default_factory=now_utc)
    until: datetime = Field(index=True)
    ended_at: Optional[datetime] = None
    client_id: str = Field(default="", index=True)


class CheckIn(Placed, table=True):
    """A two-tap mood and energy check (Phase 4, slice A), 1 (low) to 5 (high), with an optional note."""
    id: Optional[int] = Field(default=None, primary_key=True)
    mood: int
    energy: int
    note: str = ""
    client_id: str = Field(default="", index=True)
    created_at: datetime = Field(default_factory=now_utc, index=True)
    tags: str = ""
    source: str = "phone"


class LogEntry(Placed, table=True):
    """A captain's log entry (Phase 4, slice B): one line or longer, typed. Removing hides it; never deleted."""
    id: Optional[int] = Field(default=None, primary_key=True)
    text: str = Field(default="", max_length=4000)
    day: date = Field(index=True)  # the Melbourne date it's about
    archived: bool = False
    client_id: str = Field(default="", index=True)
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class Win(Placed, table=True):
    """A win Marcus added himself (Phase 4, slice B). Automatic wins are read from where they happen, not copied here."""
    id: Optional[int] = Field(default=None, primary_key=True)
    title: str = Field(default="", max_length=200)
    day: date = Field(index=True)
    archived: bool = False
    client_id: str = Field(default="", index=True)
    created_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class ObservatorySettings(SQLModel, table=True):
    """One row: the wind-down time and routine, and the captain's log prompt (Phase 4, slice B)."""
    id: Optional[int] = Field(default=None, primary_key=True)
    winddown_time: str = ""  # "HH:MM" Melbourne time, empty = off
    winddown_routine_id: Optional[int] = None
    log_prompt: bool = True  # the gentle "What went well today?" in the Observatory
    log_prompt_hidden_on: Optional[date] = None  # "Not today"
    updated_at: datetime = Field(default_factory=now_utc)


class HealthDay(SQLModel, table=True):
    """One day's total for one kind of Apple Health reading (Phase 4, slice C). Raw samples stay on the phone.
    A resend replaces the day's value (the phone always sends the whole day's total)."""
    id: Optional[int] = Field(default=None, primary_key=True)
    day: date = Field(index=True)  # Melbourne date
    kind: str = Field(index=True)  # see health.KINDS: sleep, heart rate, energy, steps, weight, food, workouts
    value: float = 0
    source: str = "health"  # health (Apple Health) or sample (the simulator's debug button)
    updated_at: datetime = Field(default_factory=now_utc)


class EnergyProfile(SQLModel, table=True):
    """The Kitchen's daily energy budget (Phase 4, slice D). One row. Worked out from height, weight, age and activity
    (Mifflin-St Jeor), unless Marcus types his own number."""
    id: Optional[int] = Field(default=1, primary_key=True)
    height_cm: Optional[float] = None
    weight_kg: Optional[float] = None  # used when Apple Health has no weight
    birth_year: Optional[int] = None
    body: str = ""  # male or female (the formula differs); empty until set up
    activity: str = "light"  # an ordinary day without workouts: sitting, light, on_feet, physical
    override_kj: Optional[int] = None  # his own base budget, replacing the worked-out one
    evening_check: bool = False  # one optional evening "log dinner?" from the Cook
    updated_at: datetime = Field(default_factory=now_utc)


class Food(Placed, table=True):
    """A food Marcus has used or made (Phase 4, slice D): cached from Open Food Facts, or his own. Values per 100 g."""
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True, max_length=200)
    brand: str = ""
    code: str = Field(default="", index=True)  # Open Food Facts barcode; empty for his own
    kj_100g: float = 0
    protein_100g: float = 0
    carbs_100g: float = 0
    fat_100g: float = 0
    serving_g: Optional[float] = None
    serving_label: str = ""
    favourite: bool = False
    archived: bool = False
    last_used_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "own"  # own or off (Open Food Facts)


class MealLog(Placed, table=True):
    """One thing eaten (Phase 4, slice D). Totals are stored, so a later change to the food doesn't rewrite history.
    Removing hides it. `status` suggested (a photo guess, slice E) doesn't count until accepted."""
    id: Optional[int] = Field(default=None, primary_key=True)
    day: date = Field(index=True)  # Melbourne date
    meal: str = "snack"  # breakfast, lunch, dinner, snack
    name: str = Field(default="", max_length=200)
    food_id: Optional[int] = Field(default=None, foreign_key="food.id")
    recipe_id: Optional[int] = Field(default=None, foreign_key="recipe.id")
    grams: Optional[float] = None
    kj: float = 0
    protein_g: float = 0
    carbs_g: float = 0
    fat_g: float = 0
    status: str = "logged"  # logged or suggested
    archived: bool = False
    client_id: str = Field(default="", index=True)
    created_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"  # phone, quick, meal, photo
    # Slice E: a meal photo the Cook reads. ai_state reading -> ready, or waiting (caps; tried again later) or failed.
    photo: str = ""
    ai_state: str = ""
    ai_items: str = "[]"  # [{name, grams}] the Cook saw on the plate
    ai_source: str = ""
    ai_attempts: int = 0


class Recipe(Placed, table=True):
    """A saved meal or recipe (Phase 4, slice D): a list of foods and amounts, logged in one tap. Slice E plans dinners
    from these. `items` is JSON: [{food_id, name, grams, kj, protein_g, carbs_g, fat_g}] for the whole recipe."""
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(max_length=200)
    items: str = "[]"
    serves: int = 1
    method: str = ""
    archived: bool = False
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class MealPlan(Placed, table=True):
    """A planned dinner (Phase 4, slice E): one saved meal on one day. Clearing a day hides the row."""
    id: Optional[int] = Field(default=None, primary_key=True)
    day: date = Field(index=True)
    meal: str = "dinner"
    recipe_id: int = Field(foreign_key="recipe.id")
    serves: float = 1
    archived: bool = False
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class GroceryItem(Placed, table=True):
    """One line on the Kitchen's grocery list (slice E). `from_plan` lines are rebuilt from the planned dinners by plain
    rules (ticks kept by name); his own lines stay until he clears them. Clearing hides, never deletes."""
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(max_length=200)
    key: str = Field(default="", index=True)  # lower-case name, how plan lines are matched
    amount: str = Field(default="", max_length=60)
    grams: Optional[float] = None
    from_plan: bool = False
    ticked: bool = False
    archived: bool = False
    client_id: str = Field(default="", index=True)
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"  # phone or plan


class TrainingPlan(Placed, table=True):
    """The Gym's training plan (Phase 4, slice F), as plain data. Written with the Coach in chat (approval card) or
    picked from a starter plan by Marcus. One is active; a new one archives the old (kept, never deleted).
    `days` is JSON: [{key, name, kind (strength or run), minutes, outdoor, exercises: [{name, sets, reps, weight_kg,
    step_kg, rest_s}]}] in the order they rotate."""
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(default="", max_length=120)
    goal: str = Field(default="", max_length=300)
    days_per_week: int = 3
    place: str = "gym"  # gym or home
    equipment: str = "[]"  # JSON list of words
    injuries: str = Field(default="", max_length=500)
    days: str = "[]"
    status: str = Field(default="active", index=True)  # active or archived
    written_by: str = ""  # a crew member's name, or "you" for a starter plan
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"  # phone (starter) or crew


class Workout(Placed, table=True):
    """One workout (slice F): done (with its sets) or skipped. The phone sends a finished workout in one write, so it
    can be logged with no signal. `kj` is a plain estimate so the Kitchen's gauge can count it."""
    id: Optional[int] = Field(default=None, primary_key=True)
    day: date = Field(index=True)  # Melbourne date
    plan_id: Optional[int] = Field(default=None, foreign_key="trainingplan.id")
    day_key: str = ""
    name: str = Field(default="", max_length=120)
    kind: str = "strength"  # strength or run
    status: str = "done"  # done or skipped
    shortened: bool = False
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    minutes: int = 0
    kj: float = 0
    note: str = Field(default="", max_length=500)
    archived: bool = False
    client_id: str = Field(default="", index=True)
    created_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class WorkoutSet(SQLModel, table=True):
    """One set in a workout (slice F): what was aimed for and what he did."""
    id: Optional[int] = Field(default=None, primary_key=True)
    workout_id: int = Field(foreign_key="workout.id", index=True)
    exercise: str = Field(max_length=120, index=True)
    set_no: int = 1
    target_reps: int = 0
    reps: int = 0
    weight_kg: float = 0
    done: bool = False


class BodyMeasure(Placed, table=True):
    """One tape measurement or weigh-in for the build tracker (Phase 4, slice G): waist, neck, hips, chest, arm,
    thigh in cm, or weight in kg. A remove hides it."""
    id: Optional[int] = Field(default=None, primary_key=True)
    day: date = Field(index=True)  # Melbourne date
    kind: str = Field(index=True)  # see build.KINDS
    value: float = 0
    note: str = Field(default="", max_length=200)
    archived: bool = False
    client_id: str = Field(default="", index=True)
    created_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class GymPlace(Placed, table=True):
    """Somewhere Marcus trains (Phase 4, plan editor): a gym, home, a hotel. `key` is made on the phone so a new place
    works offline ("gym" and "home" to begin with). `equipment` is a JSON list of gym_library.EQUIPMENT keys.
    `today` marks the place he picked for today only. A remove hides it."""
    id: Optional[int] = Field(default=None, primary_key=True)
    key: str = Field(index=True, max_length=60)
    name: str = Field(default="", max_length=60)
    kind: str = "gym"  # gym or home: a starter plan splits upper/lower at a gym, full body elsewhere
    equipment: str = "[]"
    today: Optional[date] = None
    archived: bool = False
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class AdminItem(Placed, table=True):
    """Life admin in the Quarters (Phase 5, slice A): a renewal, an appointment, an enrolment or a document.
    `due` is the next date it matters; `warn_days` is how far ahead it joins the pressing list. A renewal with
    `repeat_months` rolls its date on when he marks it done. A document has no date: `kept_at` says where it is,
    never the document itself. `person` is who it's for (him, Flynn, the car). A remove hides it."""
    id: Optional[int] = Field(default=None, primary_key=True)
    client_id: str = Field(default="", index=True)
    kind: str = Field(default="renewal", index=True)  # renewal, appointment, enrolment or document
    title: str = Field(default="", max_length=160)
    person: str = Field(default="", max_length=60)
    due: Optional[date] = Field(default=None, index=True)
    due_time: str = ""  # "HH:MM" for an appointment, local time
    warn_days: int = 14
    repeat_months: int = 0  # 0 = once
    place: str = Field(default="", max_length=160)  # where an appointment is
    kept_at: str = Field(default="", max_length=160)  # where a document is kept
    cost_cents: Optional[int] = None
    notes: str = Field(default="", max_length=1000)
    status: str = Field(default="open", index=True)  # open or done
    done_on: Optional[date] = None  # last time it was done
    archived: bool = False
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class HomeJob(Placed, table=True):
    """A repeating job around the house (Phase 5, slice B): bins, mowing, filters, gutters, smoke alarms.
    `next_due` rolls on by `every_days` when he marks it done, keeping its rhythm. `evening_before` shows it on the
    Bridge the evening before it's due (bin night). A remove hides it."""
    id: Optional[int] = Field(default=None, primary_key=True)
    client_id: str = Field(default="", index=True)
    title: str = Field(default="", max_length=160)
    every_days: int = 7
    next_due: Optional[date] = Field(default=None, index=True)
    last_done: Optional[date] = None
    warn_days: int = 0
    evening_before: bool = False
    notes: str = Field(default="", max_length=1000)
    archived: bool = False
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class HomeProject(Placed, table=True):
    """A renovation or furniture project (Phase 5, slice B) with a few steps. `steps` is JSON: [{text, done}].
    `status` is open or done. A remove hides it."""
    id: Optional[int] = Field(default=None, primary_key=True)
    client_id: str = Field(default="", index=True)
    title: str = Field(default="", max_length=160)
    steps: str = "[]"
    budget_cents: Optional[int] = None
    notes: str = Field(default="", max_length=1000)
    status: str = Field(default="open", index=True)
    archived: bool = False
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class WishItem(Placed, table=True):
    """Something wanted (Phase 5): for the house (`for_person` "home") or remembered for someone (slice D, "wife").
    A price can become a savings goal on the Bridge (`goal_id`). `status` is wanted, got or removed (hidden)."""
    id: Optional[int] = Field(default=None, primary_key=True)
    client_id: str = Field(default="", index=True)
    title: str = Field(default="", max_length=160)
    for_person: str = Field(default="home", index=True, max_length=60)
    price_cents: Optional[int] = None
    link: str = Field(default="", max_length=500)
    notes: str = Field(default="", max_length=1000)
    goal_id: Optional[int] = None
    status: str = Field(default="wanted", index=True)
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class Warranty(Placed, table=True):
    """A warranty or manual (Phase 5, slice B): the item, where and when it was bought, when cover ends, and a link
    to the manual or receipt. A remove hides it."""
    id: Optional[int] = Field(default=None, primary_key=True)
    client_id: str = Field(default="", index=True)
    item: str = Field(default="", max_length=160)
    bought_at: str = Field(default="", max_length=160)
    bought_on: Optional[date] = None
    ends_on: Optional[date] = Field(default=None, index=True)
    link: str = Field(default="", max_length=500)
    notes: str = Field(default="", max_length=1000)
    archived: bool = False
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class ShoppingItem(Placed, table=True):
    """One line on the house shopping list (Phase 5, slice B): hardware, cleaning, bits for a project. Groceries stay
    in the Kitchen's list and show alongside. Clearing hides, never deletes."""
    id: Optional[int] = Field(default=None, primary_key=True)
    client_id: str = Field(default="", index=True)
    name: str = Field(default="", max_length=200)
    amount: str = Field(default="", max_length=60)
    ticked: bool = False
    archived: bool = False
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class Person(Placed, table=True):
    """Someone in Marcus's life (Phase 5, slice C), typed in by him: family or friend for now; his wife ("partner")
    and the kids ("child") use the same table in slices D and E. `catchup_days` is how often he'd like to be in touch
    (0 = no rhythm); `last_in_touch` is the last day he was. A remove hides them."""
    id: Optional[int] = Field(default=None, primary_key=True)
    client_id: str = Field(default="", index=True)
    name: str = Field(default="", max_length=80)
    circle: str = Field(default="family", index=True, max_length=20)  # family, friend, partner or child
    relationship: str = Field(default="", max_length=60)  # "Brother", "Mum", "Uni friend"
    catchup_days: int = 0
    last_in_touch: Optional[date] = None
    contact_id: Optional[int] = None  # a Phase 2 contact, if he links one
    datenight_days: int = 0  # his wife (slice D): how often he'd like a date night; 0 = no rhythm
    break_days: int = 0  # his wife (slice D): how often to plan her a break day; 0 = no rhythm
    school: str = Field(default="", max_length=120)  # a child (slice E): kinder or school, and the room or year
    school_info: str = Field(default="", max_length=1000)  # a child: teacher, times, what to bring, phone numbers
    notes: str = Field(default="", max_length=1000)
    archived: bool = False
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class KeyDate(Placed, table=True):
    """A date that comes round every year (Phase 5, slice C): a birthday, an anniversary or another day to remember.
    `year` is optional (so "turning 40" only shows when he knows it). It joins the pressing list `warn_days` ahead;
    `done_year` is the year he marked it handled (card sent, gift sorted), so it drops off until next year."""
    id: Optional[int] = Field(default=None, primary_key=True)
    client_id: str = Field(default="", index=True)
    person_id: Optional[int] = Field(default=None, index=True)
    kind: str = Field(default="birthday", max_length=20)  # birthday, anniversary or other
    title: str = Field(default="", max_length=160)  # for an anniversary or other date; a birthday uses the person's name
    month: int = 1
    day: int = 1
    year: Optional[int] = None
    warn_days: int = 14
    done_year: Optional[int] = None
    notes: str = Field(default="", max_length=1000)
    archived: bool = False
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class GiftIdea(Placed, table=True):
    """A gift idea kept for one person (Phase 5, slice C). `status` is idea, bought, given or removed (hidden)."""
    id: Optional[int] = Field(default=None, primary_key=True)
    client_id: str = Field(default="", index=True)
    person_id: int = Field(index=True)
    text: str = Field(default="", max_length=200)
    price_cents: Optional[int] = None
    link: str = Field(default="", max_length=500)
    status: str = Field(default="idea", index=True)
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class Gathering(Placed, table=True):
    """A get-together (Phase 5, slice C): a family dinner, a catch-up, a party he's planning. `people` is a JSON list
    of person ids; `guests` is JSON [{name, bringing}] for who's coming and what they're bringing. When it's marked
    done, everyone in it counts as in touch that day. `status` is planned, done or cancelled."""
    id: Optional[int] = Field(default=None, primary_key=True)
    client_id: str = Field(default="", index=True)
    title: str = Field(default="", max_length=160)
    on: Optional[date] = Field(default=None, index=True)
    at_time: str = ""  # "HH:MM", local
    place: str = Field(default="", max_length=160)
    people: str = "[]"
    guests: str = "[]"
    notes: str = Field(default="", max_length=1000)
    status: str = Field(default="planned", index=True)
    archived: bool = False
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class Milestone(Placed, table=True):
    """Something a child did for the first time, or a day worth keeping (Phase 5, slice E): first steps, first day of
    kinder. `on` is the day it happened. A remove hides it."""
    id: Optional[int] = Field(default=None, primary_key=True)
    client_id: str = Field(default="", index=True)
    person_id: int = Field(index=True)
    title: str = Field(default="", max_length=160)
    on: Optional[date] = None
    notes: str = Field(default="", max_length=1000)
    archived: bool = False
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class ActivityIdea(Placed, table=True):
    """An idea from a list Marcus keeps (Phase 5): date nights now (`for_whom` "date"), the kids' activities in slice E
    ("kids"). Plain rules pick from it for a free evening and the weather. `setting` is indoor, outdoor or either;
    `cost` is 0 (free) to 3 ($$$). `last_used` keeps the picks rotating. A remove hides it."""
    id: Optional[int] = Field(default=None, primary_key=True)
    client_id: str = Field(default="", index=True)
    for_whom: str = Field(default="date", index=True, max_length=20)
    text: str = Field(default="", max_length=160)
    setting: str = Field(default="either", max_length=10)
    cost: int = 1
    notes: str = Field(default="", max_length=1000)
    last_used: Optional[date] = None
    archived: bool = False
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class Trip(Placed, table=True):
    """A trip (Phase 5, slice F), kept like a goal: dates, a savings goal in the Vault (`goal_id`, made on his tap), a booking
    checklist, a packing list and an itinerary (`tripitem`). `climate` (hot, warm, mild, cold; "" = go by the season) and
    `wet` shape the Stylist's packing picks; `near_home` means the home forecast applies once it's in range. Nothing about
    the destination is sent anywhere. `status` is planning, done or cancelled; a remove hides it."""
    id: Optional[int] = Field(default=None, primary_key=True)
    client_id: str = Field(default="", index=True)
    title: str = Field(default="", max_length=160)
    place: str = Field(default="", max_length=160)
    starts: Optional[date] = None
    ends: Optional[date] = None
    budget_cents: Optional[int] = None
    goal_id: Optional[int] = Field(default=None, index=True)
    climate: str = Field(default="", max_length=10)
    wet: bool = False
    near_home: bool = False
    notes: str = Field(default="", max_length=2000)
    status: str = Field(default="planning", index=True, max_length=20)
    archived: bool = False
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class TripItem(Placed, table=True):
    """One line of a trip (Phase 5, slice F): a booking (flights, stay…), something to pack, or an itinerary item.
    A packing row with no `trip_id` is part of Marcus's usual packing list. An itinerary item with a time becomes a ghost
    block in Navigation (`block_id`) that he confirms. A remove hides it."""
    id: Optional[int] = Field(default=None, primary_key=True)
    client_id: str = Field(default="", index=True)
    trip_id: Optional[int] = Field(default=None, index=True)
    kind: str = Field(default="packing", index=True, max_length=20)
    title: str = Field(default="", max_length=160)
    done: bool = False
    on: Optional[date] = None
    at_time: str = Field(default="", max_length=5)
    end_time: str = Field(default="", max_length=5)
    place: str = Field(default="", max_length=160)
    cost_cents: Optional[int] = None
    ref: str = Field(default="", max_length=120)
    notes: str = Field(default="", max_length=1000)
    sort: int = 0
    block_id: Optional[int] = None
    archived: bool = False
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class RecItem(Placed, table=True):
    """Something on the Rec Room list (Phase 5, slice G): a show, film, game, book or podcast, added by hand.
    `status` is want (the list), playing (now playing), done (history) or dropped. Progress is season and episode,
    a percent, or a chapter, whichever fits. `minutes` is a sitting: an episode, the film, a game session, a chapter.
    `effort` is easy or focused. `genres` and `people` are JSON lists (from TMDB/RAWG once linked, or typed).
    `external` is "tmdb:movie:603", "tmdb:tv:1396" or "rawg:3498" once linked; only the title and that id are ever sent out."""
    id: Optional[int] = Field(default=None, primary_key=True)
    client_id: str = Field(default="", index=True)
    kind: str = Field(default="show", index=True, max_length=20)
    title: str = Field(default="", max_length=200)
    status: str = Field(default="want", index=True, max_length=20)
    minutes: Optional[int] = None
    episodes: Optional[int] = None
    season: Optional[int] = None
    episode: Optional[int] = None
    percent: Optional[int] = None
    chapter: str = Field(default="", max_length=80)
    effort: str = Field(default="easy", max_length=10)
    rating: Optional[int] = None
    genres: str = "[]"
    people: str = "[]"
    year: Optional[int] = None
    external: str = Field(default="", index=True, max_length=60)
    started_on: Optional[date] = None
    finished_on: Optional[date] = None
    notes: str = Field(default="", max_length=1000)
    sort: int = 0
    archived: bool = False
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class ReleaseWatch(Placed, table=True):
    """A release or recommendation the ship found (Phase 5, slice G), cached from TMDB or RAWG once a day.
    `shelf` is coming (a new film, season or game) or like (something existing he might like). `state` is new, added
    (now on his list) or not_for_me (remembered, never shown again). `reason` says why it's here in plain words."""
    id: Optional[int] = Field(default=None, primary_key=True)
    external: str = Field(default="", index=True, max_length=60)
    kind: str = Field(default="film", max_length=20)
    title: str = Field(default="", max_length=200)
    shelf: str = Field(default="like", index=True, max_length=10)
    release_on: Optional[date] = None
    reason: str = Field(default="", max_length=200)
    genres: str = "[]"
    year: Optional[int] = None
    minutes: Optional[int] = None
    state: str = Field(default="new", index=True, max_length=20)
    checked_at: datetime = Field(default_factory=now_utc)
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "rule:releases"


class Skill(Placed, table=True):
    """A skill in the Library (Phase 5, slice H), any he likes: piano, Spanish, mixing. Levels run 1–10; `level` is
    worked out from the checklist by plain rules (every step of a level and those below it ticked) and kept here for
    the carousel. `minutes_week` is his practice goal. `card_id` is Iris's checklist approval card, when he asked."""
    id: Optional[int] = Field(default=None, primary_key=True)
    client_id: str = Field(default="", index=True)
    title: str = Field(default="", max_length=120)
    area: str = Field(default="", max_length=60)
    why: str = Field(default="", max_length=300)
    level: int = 0
    minutes_week: int = 60
    card_id: Optional[int] = None
    notes: str = Field(default="", max_length=1000)
    sort: int = 0
    archived: bool = False
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class SkillLevel(Placed, table=True):
    """One step on a skill's checklist (Phase 5, slice H): what he can do at `level` (1–10). Written by Iris (approved
    on a card) or by him. Ticking is his; the app never guesses."""
    id: Optional[int] = Field(default=None, primary_key=True)
    client_id: str = Field(default="", index=True)
    skill_id: int = Field(index=True)
    level: int = 1
    title: str = Field(default="", max_length=200)
    done: bool = False
    done_on: Optional[date] = None
    sort: int = 0
    archived: bool = False
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"  # phone, or crew:Iris


class PracticeLog(Placed, table=True):
    """Practice time for a skill (Phase 5, slice H), logged by hand. Confirmed blocks tagged with the skill also count,
    worked out from the blocks themselves, so they never need a row here."""
    id: Optional[int] = Field(default=None, primary_key=True)
    client_id: str = Field(default="", index=True)
    skill_id: int = Field(index=True)
    on: date
    minutes: int = 30
    note: str = Field(default="", max_length=300)
    archived: bool = False
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class LearnItem(Placed, table=True):
    """Something on the learning list (Phase 5, slice H): a course, book, tutorial or video, for a skill or none.
    `status` is want, doing or done; `percent` is how far through."""
    id: Optional[int] = Field(default=None, primary_key=True)
    client_id: str = Field(default="", index=True)
    skill_id: Optional[int] = Field(default=None, index=True)
    kind: str = Field(default="course", max_length=20)
    title: str = Field(default="", max_length=200)
    link: str = Field(default="", max_length=500)
    status: str = Field(default="want", index=True, max_length=20)
    percent: Optional[int] = None
    notes: str = Field(default="", max_length=1000)
    sort: int = 0
    archived: bool = False
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class Trophy(Placed, table=True):
    """A trophy or badge (Phase 5, slice I), awarded once by plain rules for a finished goal, quest, streak or
    milestone. `key` names the rule and the thing ("quest:12", "habit:3:30"), so it's never awarded twice and stays
    even if the thing is later undone. `kind` is trophy or badge; `tier` bronze, silver or gold."""
    id: Optional[int] = Field(default=None, primary_key=True)
    key: str = Field(default="", index=True, max_length=80)
    kind: str = "trophy"
    tier: str = "bronze"
    title: str = Field(default="", max_length=160)
    detail: str = Field(default="", max_length=300)
    earned_on: Optional[date] = None
    seen: bool = False
    unlock_key: str = ""  # the decoration or crew look it unlocked, if any
    archived: bool = False
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "rule:rewards"


class Unlock(Placed, table=True):
    """Something a trophy unlocked (Phase 5, slice I): a decoration for a room diorama (`kind` decor) or a crew look
    part (`kind` avatar, `part` and `option` in the avatar builder). A decoration's `room` is where he placed it
    ("" = put away); `room` stays "" for crew looks."""
    id: Optional[int] = Field(default=None, primary_key=True)
    key: str = Field(default="", index=True, max_length=60)
    kind: str = "decor"
    part: str = ""
    option: str = ""
    label: str = Field(default="", max_length=80)
    trophy_id: Optional[int] = None
    earned_on: Optional[date] = None
    archived: bool = False
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "rule:rewards"


class Treat(Placed, table=True):
    """A real treat Marcus sets himself (Phase 5, slice I; optional, off by default): "finish the EP → new
    headphones". `for_kind` is quest, goal or other, with `for_id`. `status` is waiting, earned or had. Never bought
    for him; the Vault only says whether it fits."""
    id: Optional[int] = Field(default=None, primary_key=True)
    client_id: str = Field(default="", index=True)
    title: str = Field(default="", max_length=120)
    for_kind: str = "other"
    for_id: Optional[int] = None
    for_title: str = Field(default="", max_length=160)
    cost_cents: Optional[int] = None
    status: str = "waiting"
    earned_on: Optional[date] = None
    had_on: Optional[date] = None
    archived: bool = False
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class RewardSettings(SQLModel, table=True):
    """One row (id 1): whether real treats are on. Off by default."""
    id: Optional[int] = Field(default=None, primary_key=True)
    treats_on: bool = False
    updated_at: datetime = Field(default_factory=now_utc)


class WeekPlan(Placed, table=True):
    """Sunday planning (catch-up slice B): one row per week, keyed by its Monday. `focus_goal_ids` is a JSON list of one
    or two goals that score higher on the Bridge all that week; `energy` is how last week felt (1 low to 5 high).
    `locked_at` is when he said "Lock it in". Plain rules; nothing is written by AI."""
    week_start: date = Field(primary_key=True)
    focus_goal_ids: str = "[]"
    energy: Optional[int] = None
    locked_at: Optional[datetime] = None
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class BankTransaction(Placed, table=True):
    """One line of a bank statement imported from a CSV (catch-up slice D). Money is integer cents: negative is money
    out. `fingerprint` (date, amount, tidied description and which repeat it is in that file) stops a re-import doubling
    up. `category_by` is "rule" or "you" (a hand correction, which a later rule never overwrites). No bank logins."""
    id: Optional[int] = Field(default=None, primary_key=True)
    posted_on: date = Field(index=True)
    amount_cents: int
    description: str = Field(default="", max_length=300)
    merchant: str = Field(default="", max_length=120, index=True)
    category: str = Field(default="Other", max_length=40, index=True)
    category_by: str = "rule"
    account: str = Field(default="", max_length=80)
    fingerprint: str = Field(unique=True, index=True)
    import_id: Optional[int] = Field(default=None, index=True)
    created_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "csv"


class SpendRule(Placed, table=True):
    """A plain categorising rule Marcus taught by correcting a transaction: any description with this merchant goes to
    this category. His rules win over the built-in starter list."""
    id: Optional[int] = Field(default=None, primary_key=True)
    merchant: str = Field(unique=True, index=True, max_length=120)
    category: str = Field(max_length=40)
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"


class BankImport(Placed, table=True):
    """One saved statement import: what file, which layout, how many lines were new and how many were already in."""
    id: Optional[int] = Field(default=None, primary_key=True)
    file_name: str = Field(default="", max_length=200)
    layout: str = Field(default="", max_length=60)
    account: str = Field(default="", max_length=80)
    added: int = 0
    skipped: int = 0
    first_on: Optional[date] = None
    last_on: Optional[date] = None
    created_at: datetime = Field(default_factory=now_utc)
    tags: str = ""
    source: str = "phone"
