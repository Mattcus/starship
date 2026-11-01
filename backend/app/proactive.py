"""Scheduled, AI-generated crew check-ins grounded in current Starship records."""
import json
import logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlmodel import Session, select

from . import ai, calendar_service, crew_life, tools
from .models import CalendarEvent, CrewMember, FinancialProfile, Nudge, Opportunity, Project, ProactiveReview, ReceivedIncome

log = logging.getLogger(__name__)


def _review_context(session: Session) -> str:
    timezone_name = calendar_service.working_hours()["timezone"]
    zone = ZoneInfo(timezone_name)
    now = datetime.now(zone)
    today = now.date()

    def relative(value):
        if value is None:
            return "no date recorded"
        days = (value - today).days
        if days == 0:
            return "today"
        if days > 0:
            return f"{days} day{'s' if days != 1 else ''} from today"
        days = abs(days)
        return f"{days} day{'s' if days != 1 else ''} ago"

    projects = tools.list_projects(session)
    project_rows, task_rows = [], []
    grouped = tools.tasks_by_project(session)
    for project in projects:
        project_rows.append(
            f"- {project.title} (project id {project.id}): work_type={project.work_type}; status={project.status}; priority={project.priority}; "
            f"progress={project.progress}%; deadline={project.deadline or 'none'} ({relative(project.deadline)}); "
            f"deadline_status={project.deadline_status}; scope_status={project.scope_status}"
        )
        for task in grouped.get(project.id, []):
            task_rows.append(
                f"- EXACT TRACKED TASK TITLE: {task.title!r}; project={project.title!r}; task_id={task.id}; "
                f"status={task.status}; due={task.due_date or 'none'} ({relative(task.due_date)})"
            )
    project_state = "\n".join(project_rows) or "No projects are currently stored."
    task_state = "\n".join(task_rows) or "No tracked task records exist. Do not claim that any task is tracked."

    opportunities = session.exec(select(Opportunity).order_by(Opportunity.updated_at.desc())).all()
    opportunity_state = "\n".join(
        f"- {item.title!r}: type={item.opportunity_type}; stage={item.pipeline_stage}; fit={item.fit_score if item.fit_score is not None else 'not rated'}; "
        f"deadline={item.deadline or 'none'} ({relative(item.deadline)}); event={item.event_date or 'none'} ({relative(item.event_date)})"
        for item in opportunities if item.pipeline_stage not in {"closed", "declined", "archived"}
    ) or "No open opportunities are stored."

    receipts = session.exec(select(ReceivedIncome).order_by(ReceivedIncome.received_on)).all()
    financial = session.get(FinancialProfile, 1)
    this_month = sum(row.amount_cents for row in receipts if row.received_on.year == today.year and row.received_on.month == today.month)
    previous_month_date = today.replace(day=1) - timedelta(days=1)
    previous_month = sum(row.amount_cents for row in receipts if row.received_on.year == previous_month_date.year and row.received_on.month == previous_month_date.month)
    latest_receipt = max((row.received_on for row in receipts), default=None)
    tracked_months = ((today.year - min(row.received_on.year for row in receipts)) * 12 + today.month - min(row.received_on.month for row in receipts) + 1) if receipts else 0
    tracked_average = round(sum(row.amount_cents for row in receipts) / tracked_months) if tracked_months else 0
    project_by_id = {project.id: project for project in projects}
    recent_receipts = "\n".join(
        f"- {row.received_on.isoformat()}: ${row.amount_cents/100:,.2f} AUD for {project_by_id[row.project_id].title if row.project_id in project_by_id else 'a deleted project'} ({row.receipt_type})"
        for row in receipts[-12:]
    ) or "No actual receipt entries have been logged."
    income_state = (f"Actual receipts entered by Marcus only (not invoices): recorded total ${sum(row.amount_cents for row in receipts)/100:,.2f} AUD; "
                    f"this calendar month ${this_month/100:,.2f}; previous calendar month ${previous_month/100:,.2f}; "
                    f"average since first recorded receipt ${tracked_average/100:,.2f}/month across {tracked_months} tracked months; "
                    f"latest receipt {latest_receipt.isoformat() if latest_receipt else 'none recorded'}. "
                    f"Current user-entered replacement-income target ${financial.replacement_income_target:,.2f}/month." if receipts and financial and financial.replacement_income_target is not None else
                    f"Actual receipts entered by Marcus only (not invoices): total ${sum(row.amount_cents for row in receipts)/100:,.2f} AUD; "
                    f"this month ${this_month/100:,.2f}; previous month ${previous_month/100:,.2f}; "
                    f"latest receipt {latest_receipt.isoformat() if latest_receipt else 'none recorded'}. "
                    f"{'No receipts are recorded yet; do not infer that no income was earned.' if not receipts else 'No replacement-income target is set.'}")

    events = session.exec(select(CalendarEvent).where(CalendarEvent.end_at >= datetime.now(timezone.utc)).order_by(CalendarEvent.start_at).limit(40)).all()
    event_rows = []
    for event in events:
        fields = calendar_service.event_time_fields(event.start_at, event.end_at, all_day=event.all_day)
        event_date = datetime.fromisoformat(fields["local_date"]).date()
        if event.all_day:
            when = f"{fields['weekday']} {fields['local_date']} (all day)"
        else:
            start_local = datetime.fromisoformat(fields["start_at"])
            end_local = datetime.fromisoformat(fields["end_at"])
            when = f"{fields['weekday']} {fields['local_date']}, {start_local.strftime('%I:%M %p')}–{end_local.strftime('%I:%M %p')}"
        event_rows.append(f"- {event.title!r}: {when} ({relative(event_date)}; timezone {timezone_name})")
    event_state = "\n".join(event_rows) or "No upcoming cached events. The calendar may not be synced; do not assume it is clear."
    return "\n\n".join((
        f"AUTHORITATIVE CLOCK: today is {now.strftime('%A, %d %B %Y')} ({today.isoformat()}) in {timezone_name}. "
        "The app calculated every days-from-today value below. Use those values verbatim; never calculate relative dates yourself.",
        "CURRENT PROJECT RECORDS (only these project rows exist):\n" + project_state,
        "EXPLICIT TRACKED TASK RECORDS (only task rows listed here may be called tracked tasks):\n" + task_state,
        "CURRENT OPPORTUNITIES:\n" + opportunity_state,
        "CREATIVE RECEIPT TREND (user-entered actual receipts; not a complete bank feed):\n" + income_state + "\nMost recent entries:\n" + recent_receipts,
        f"UPCOMING CALENDAR EVENTS ({timezone_name}):\n" + event_state,
    ))


def _parse_review(text: str) -> dict | None:
    value = text.strip()
    if value.startswith("```"):
        value = value.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    try:
        parsed = json.loads(value)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        start, end = value.find("{"), value.rfind("}")
        if start >= 0 and end > start:
            try:
                parsed = json.loads(value[start:end + 1])
                return parsed if isinstance(parsed, dict) else None
            except json.JSONDecodeError:
                return None
    return None


async def review_member(session: Session, member: CrewMember, source_key: str) -> Nudge | None:
    """Ask a crew member to review current Starship data and message only if useful."""
    prior = session.exec(select(ProactiveReview).where(ProactiveReview.source_key == source_key)).first()
    if prior:
        return None
    context = _review_context(session)
    slot = source_key.rsplit("-", 1)[-1]
    cadence = ("morning start-of-day check-in: identify today's most meaningful next action, account for deadlines and calendar availability, "
               "and ask Marcus what he will commit to today (suggest one specific commitment if none is recorded for today)"
               if slot == "morning" else
               "evening check-out: ask how today's recorded commitments went (name them), acknowledge shipped progress when records show it, "
               "name any deadline risk, and choose one small next action for tomorrow")
    name = member.name.casefold()
    if name == "eleanor":
        remit = "Lead on practical execution: recommend one next action, resolve a project blocker or deadline uncertainty, and identify realistic jobs or funding that can support the chosen plan. Protect focus; do not suggest switching projects just because another idea is newer."
    elif name == "clara":
        remit = "Lead on personal and Flammington Studios publicity and marketing: surface relevant interviews, podcasts, journalism, panels, showcases, events, release publicity, and thoughtful cold outreach. Avoid influencer tactics and trend chasing."
    elif name == "maya":
        remit = "Lead on health, capacity, sustainable workload, career fit, flexible work, and financial/lifestyle progress. Surface suitable jobs, professional development, grants, and events only when the likely effort fits the user's capacity and goals."
    else:
        remit = "Review opportunities in your own discipline, including suitable jobs, events, grants, competitions, funding, publicity, useful relationships, and cold outreach."
    system = f"""You are {member.name}, {member.role}, checking in proactively while Marcus is away.
Personality: {member.personality or 'thoughtful and practical'}
Your specific remit: {remit}
This is the scheduled {slot} check-in ({cadence}). Send one concise, useful message at this scheduled check-in. Ground suggestions in current records, and be transparent if the calendar is not freshly synced. If there are no projects yet, make the check-in useful by reminding Marcus that he can create a project by chatting with the crew; do not invent work or import old personal memories. Use only the current project, explicit tracked-task, opportunity, and calendar rows below. No saved memories or earlier chat history are supplied. Never invent a tracked task or say a task is being tracked unless its exact title appears in EXPLICIT TRACKED TASK RECORDS. Do not derive dates or weekdays; use the app-calculated day offsets and supplied weekday/date. Do not describe an event as an early-morning or late-night work session unless the calendar row gives that exact local time. A completed project has no open work unless explicitly reopened. For a scheduled check-in, do not skip the message: if no deadline, opportunity, task, or progress item needs attention, offer a light accountability prompt grounded in the current empty or quiet state.
You are messaging Marcus directly in your private chat with him, so write as yourself, conversationally; he can reply to you there.
How you work: {crew_life.voice_guidance(member, tools.list_crew(session))}
Your recent background work:
{crew_life.member_recent_work(session, member)}
Return only JSON: {{"should_message": true, "title": "short title", "message": "one concise message in your own voice"}}.

{crew_life.goals_context(session)}

{context}"""
    result = "fallback_message"
    nudge = None
    try:
        completion = await ai.complete(member, [
            {"role": "system", "content": system},
            {"role": "user", "content": "Review the current Starship information and decide whether there is one useful thing to bring to Marcus now."},
        ], tool_schemas=[])
        parsed = _parse_review(completion.text)
        if parsed and parsed.get("should_message") is False:
            # The crew member reviewed the records and found nothing timely.
            result = "no_message"
        elif parsed and parsed.get("should_message") is True:
            title = str(parsed.get("title") or "A note from your crew").strip()[:120]
            message = str(parsed.get("message") or "").strip()[:900]
            if message:
                nudge = Nudge(title=f"{member.name}: {title}", message=message, kind="crew_review",
                              crew_member_id=member.id, source_key=source_key)
                session.add(nudge)
                session.flush()
                result = "message"
        else:
            log.info("Crew review model returned no usable message for member %s; using scheduled check-in fallback", member.id)
    except Exception as exc:
        log.warning("Proactive review failed for crew member %s (%s)", member.id, type(exc).__name__)
    if nudge is None and result != "no_message":
        # Keep a check-in visible when the model returns malformed output or is
        # unavailable; a deliberate "nothing to report" sends nothing.
        if name == "eleanor":
            title, message = "A small next step", "What is the one project action you’d like to move forward today? I can help turn it into a clear, manageable step."
        elif name == "clara":
            title, message = "A quiet publicity check-in", "No specific publicity opportunity needs your attention from this review. If you have a release or project update coming up, I can help shape a simple, low-pressure way to share it."
        elif name == "maya":
            title, message = "A gentle check-in", "How is your capacity today? We can keep the plan small and make sure the next step still fits the creative life and flexibility you’re building toward."
        else:
            title, message = "A crew check-in", "What would make today feel meaningfully moved forward? I can help choose a practical next step based on what you have recorded."
        if slot == "evening":
            title = "A gentle end-of-day check-in"
            message = message.replace("today", "today or tomorrow")
        nudge = Nudge(title=f"{member.name}: {title}", message=message, kind="crew_review",
                      crew_member_id=member.id, source_key=source_key)
        session.add(nudge)
        session.flush()
    if nudge is not None:
        # The check-in also lands in the member's own chat tab, so Marcus can reply.
        crew_life.post_crew_message(session, member, nudge.message, kind="check_in")
    session.add(ProactiveReview(source_key=source_key, crew_member_id=member.id or 0, result=result,
                                created_at=datetime.now(timezone.utc)))
    session.commit()
    if nudge:
        session.refresh(nudge)
    return nudge


def _member_named(session: Session, *names: str) -> CrewMember | None:
    for name in names:
        member = session.exec(select(CrewMember).where(CrewMember.name == name, CrewMember.active.is_(True))).first()
        if member:
            return member
    return session.exec(select(CrewMember).where(CrewMember.active.is_(True)).order_by(CrewMember.id)).first()


def follow_ups(session: Session, today, budget: int) -> list[Nudge]:
    """Daily, deterministic follow-ups a real team would raise: stalled applications,
    overdue invoices and relationships going cold. Each lands in the owner's chat."""
    from .models import Contact, Invoice
    created: list[Nudge] = []
    week = today.strftime("%G-W%V")
    candidates = []
    stale_cutoff = datetime.now(timezone.utc) - timedelta(days=14)
    for item in session.exec(select(Opportunity).where(Opportunity.pipeline_stage.in_(["applied", "follow_up"]))).all():
        updated = item.updated_at if item.updated_at.tzinfo else item.updated_at.replace(tzinfo=timezone.utc)
        if updated <= stale_cutoff:
            owner = _member_named(session, item.recommended_by or "", "Clara" if item.opportunity_type in {"publicity", "press", "showcase"} else "Maya")
            days = (datetime.now(timezone.utc) - updated).days
            candidates.append((f"follow-up-opportunity-{item.id}-{week}", owner, f"Follow up on {item.title}",
                               f"It's been {days} days since anything moved on {item.title}. Want me to draft a short, friendly follow-up, "
                               "or should we close it off so it stops taking up headspace?"))
    for invoice in session.exec(select(Invoice).where(Invoice.status == "sent", Invoice.due_on < today)).all():
        owner = _member_named(session, "Maya", "Eleanor")
        days = (today - invoice.due_on).days
        candidates.append((f"follow-up-invoice-{invoice.id}-{week}", owner, f"Invoice overdue: {invoice.title}",
                           f"{invoice.title} (${invoice.amount_cents / 100:,.2f}) is {days} day{'s' if days != 1 else ''} past due. "
                           "A polite nudge now is normal and protects your cash flow. Want me to help word it? If it's been paid, mark it paid and I'll log the income."))
    cold_cutoff = datetime.now(timezone.utc) - timedelta(days=60)
    for contact in session.exec(select(Contact).where(Contact.last_contacted.is_not(None), Contact.relationship_status.notin_(["archived", "inactive", "do_not_contact", "declined"]))).all():
        last = contact.last_contacted if contact.last_contacted.tzinfo else contact.last_contacted.replace(tzinfo=timezone.utc)
        if last <= cold_cutoff:
            owner = _member_named(session, "Clara")
            candidates.append((f"follow-up-contact-{contact.id}-{today:%Y-%m}", owner, f"Reconnect with {contact.name}",
                               f"You haven't been in touch with {contact.name}{' at ' + contact.organisation if contact.organisation else ''} for over two months. "
                               "A short, genuine update on what you're making is a good reason to reach out. Want a draft?"))
    for key, owner, title, message in candidates:
        if len(created) >= budget or owner is None:
            break
        if session.exec(select(Nudge).where(Nudge.source_key == key)).first() is not None:
            continue
        nudge = Nudge(title=f"{owner.name}: {title}", message=message, kind="follow_up", crew_member_id=owner.id, source_key=key)
        session.add(nudge)
        crew_life.post_crew_message(session, owner, message, kind="follow_up")
        session.flush()
        created.append(nudge)
    session.commit()
    return created
