"""Minute-level meeting and reminder scheduler for a single-user Starship."""
import json
import logging
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlmodel import Session, select

from .db import engine
from .backups import backup_database
from .meetings import _as_utc, run_meeting
from .models import CalendarEvent, CrewMember, DailyBriefing, Meeting, Nudge, NotificationSettings, Opportunity, Project, ProjectTask, ProactiveReview
from .notifications import deliver_nudge, deliver_pending, settings_for, utcnow
from . import applications, comms, crew_life, crew_moments, crew_rhythm, kitchen, observatory, proactive, quarters, week_load, opportunity_intelligence, daily_briefings, schedule, weekly_review

log = logging.getLogger(__name__)
scheduler = AsyncIOScheduler(timezone="UTC")


def in_quiet_hours(now: datetime, settings: NotificationSettings) -> bool:
    try:
        local = now.astimezone(ZoneInfo(settings.timezone))
        start_text, end_text = settings.quiet_hours.split("-", 1)
        start, end = time.fromisoformat(start_text.strip()), time.fromisoformat(end_text.strip())
    except (ValueError, KeyError):
        return False
    current = local.timetz().replace(tzinfo=None)
    if start == end:
        return False
    return start <= current < end if start < end else current >= start or current < end


def _daily_count(session: Session, settings: NotificationSettings, now: datetime) -> int:
    try:
        local_now = now.astimezone(ZoneInfo(settings.timezone))
    except Exception:
        local_now = now
    start = local_now.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    return len(session.exec(select(Nudge).where(Nudge.created_at >= start, Nudge.kind != "crew_chat")).all())


def check_in_slot(local_now: datetime) -> str | None:
    """Return the active scheduled crew check-in window in local time."""
    if 8 <= local_now.hour < 12:
        return "morning"
    if 19 <= local_now.hour < 22:
        return "evening"
    return None


async def scheduler_tick() -> None:
    """Create deadline/stale-project reminders, run due meetings, and deliver push."""
    now = utcnow()
    new_nudge_ids: list[int] = []
    with Session(engine) as session:
        settings = settings_for(session)
        try:
            local_now = now.astimezone(ZoneInfo(settings.timezone))
        except Exception:
            local_now = now
        local_today = local_now.date()
        count = _daily_count(session, settings, now)
        try:
            for project in schedule.housekeeping(session, local_today):
                key = f"focus-ended-{project.id}-{local_today.isoformat()}"
                session.add(Nudge(title=f"Main focus finished: {project.title}", kind="reminder", source_key=key,
                                  message="It's back to high priority, and other work gets its usual time again. Worth a look at the plan for next week."))
            session.commit()
            applications.close_expired(session, local_today)
            applications.bring_back_due(session, local_today)
            comms.offer_content_day(session, local_today, now)  # a quiet ghost block, at most one a week
        except Exception:
            session.rollback()
            log.exception("Daily tidying failed")
        try:
            # End the scheduler's read transaction before a source scan awaits
            # network/model work; otherwise it can prevent SQLite writers from
            # committing while the collector is running.
            session.commit()
            scan_report = await opportunity_intelligence.collect_due(session, max_sources=2)
            new_opportunities = [session.get(Opportunity, item_id) for item_id in scan_report.get("new_ids", [])]
            new_opportunities = [item for item in new_opportunities if item]
            urgent = [item for item in new_opportunities if opportunity_intelligence.immediate_alert_priority(item.action_priority_score)]
            day_key = local_today.strftime("%Y%m%d")
            for item in urgent:
                if count >= settings.max_per_day:
                    break
                key = f"opportunity-urgent-{item.id}"
                if session.exec(select(Nudge).where(Nudge.source_key == key)).first():
                    continue
                nudge = Nudge(title=f"High-fit opportunity: {item.title}",
                              message=f"Fit {item.opportunity_fit_score}/100; priority {item.action_priority_score}/100; confidence {item.confidence}%.\n{item.recommended_next_action}\nSource: {item.source_url}",
                              kind="opportunity_urgent", source_key=key)
                session.add(nudge)
                session.flush()
                if nudge.id is not None:
                    new_nudge_ids.append(nudge.id)
                count += 1
            regular = [item for item in new_opportunities if item not in urgent]
            if regular:
                batch_key = "-".join(str(item.id) for item in sorted(regular, key=lambda item: item.id or 0))
                key = f"opportunity-discovery-{day_key}-{batch_key}"
                existing_nudge = session.exec(select(Nudge).where(Nudge.source_key == key)).first()
                titles = "\n".join(f"• {item.title} — fit {item.opportunity_fit_score if item.opportunity_fit_score is not None else 'not rated'}/100; priority {item.action_priority_score}/100; next: {item.recommended_next_action or 'review the source'}\n  {item.source_url}" for item in regular[:5])
                if existing_nudge is None and count < settings.max_per_day:
                    nudge = Nudge(title="New opportunity to review" if len(regular) == 1 else "New opportunities to review",
                                  message=f"Starship found {len(regular)} relevant item(s) in monitored sources. Scores are preliminary; confirm details and eligibility at the source.\n\n{titles}",
                                  kind="opportunity", source_key=key)
                    session.add(nudge)
                    session.flush()
                    if nudge.id is not None:
                        new_nudge_ids.append(nudge.id)
                    count += 1
        except Exception:
            log.exception("Scheduled opportunity source scan failed")
        snoozed = list(session.exec(select(Nudge).where(
            Nudge.status == "snoozed", Nudge.snoozed_until <= now
        )).all())
        for item in snoozed:
            item.status = "unread"
            item.snoozed_until = None
            session.add(item)
            if item.id is not None:
                new_nudge_ids.append(item.id)
        count = _daily_count(session, settings, now)
        projects = list(session.exec(select(Project).where(Project.status.in_(["active", "blocked"]))).all())
        for project in projects:
            if count >= settings.max_per_day:
                break
            if project.deadline:
                days_left = (project.deadline - local_today).days
                if 0 <= days_left <= 3:
                    key = f"deadline-{project.id}-{project.deadline.isoformat()}"
                    if session.exec(select(Nudge).where(Nudge.source_key == key)).first() is None:
                        title = "Deadline approaching" if days_left else "Deadline today"
                        nudge = Nudge(title=f"{title}: {project.title}",
                                      message=f"{project.title} is due in {days_left} day(s). It is currently {project.status} at {project.progress}%.",
                                      kind="deadline", source_key=key)
                        session.add(nudge)
                        session.flush()
                        new_nudge_ids.append(nudge.id)
                        count += 1
            if count < settings.max_per_day and project.status == "active":
                updated = project.updated_at.replace(tzinfo=timezone.utc) if project.updated_at.tzinfo is None else project.updated_at
                if now - updated.astimezone(timezone.utc) >= timedelta(days=7):
                    week_key = now.strftime("%G-W%V")
                    key = f"stale-{project.id}-{week_key}"
                    if session.exec(select(Nudge).where(Nudge.source_key == key)).first() is None:
                        nudge = Nudge(title=f"A mission has gone quiet: {project.title}",
                                      message=f"{project.title} has not been updated in at least a week. Would you like to review its next step?",
                                      kind="stale", source_key=key)
                        session.add(nudge)
                        session.flush()
                        new_nudge_ids.append(nudge.id)
                        count += 1

        all_projects = session.exec(select(Project)).all()
        project_names = {project.id: project.title for project in all_projects
                         if project.status.strip().lower() not in {"done", "complete", "completed", "archived"}}
        open_tasks = [task for task in session.exec(select(ProjectTask).where(
            ProjectTask.status.notin_(["done", "complete", "completed"])
        )).all() if task.project_id in project_names]
        for task in open_tasks:
            if count >= settings.max_per_day:
                break
            if not task.due_date or schedule.is_fixed(task):
                continue
            days_left = (task.due_date - local_today).days
            if days_left > 2:
                continue
            key = f"task-deadline-{task.project_id}-{task.id}-{task.due_date.isoformat()}"
            if session.exec(select(Nudge).where(Nudge.source_key == key)).first() is not None:
                continue
            project_name = project_names.get(task.project_id, "a Starship project")
            if days_left < 0:
                title = f"Overdue task: {task.title}"
                timing = f"It was due {abs(days_left)} day(s) ago."
            elif days_left == 0:
                title = f"Task due today: {task.title}"
                timing = "It is due today."
            else:
                title = f"Task deadline approaching: {task.title}"
                timing = f"It is due in {days_left} day(s)."
            nudge = Nudge(title=title,
                          message=f"{task.title} · {project_name}. {timing} Check the project page for the current task list and next step.",
                          kind="task_deadline", source_key=key)
            session.add(nudge)
            session.flush()
            if nudge.id is not None:
                new_nudge_ids.append(nudge.id)
            count += 1

        event_rows = list(session.exec(select(CalendarEvent).where(
            CalendarEvent.start_at >= now, CalendarEvent.start_at <= now + timedelta(hours=24)
        ).order_by(CalendarEvent.start_at)).all())
        classifier = schedule.Classifier(session)
        for event in event_rows:
            if count >= settings.max_per_day:
                break
            # Only events worth preparing for earn a notification; Marcus knows when he's at his day job or at dinner.
            if not classifier.important(event) and classifier.role(event) != "project":
                continue
            key = f"calendar-event-{event.id}-{event.start_at.isoformat()}"
            if session.exec(select(Nudge).where(Nudge.source_key == key)).first() is not None:
                continue
            start_at = event.start_at.replace(tzinfo=timezone.utc) if event.start_at.tzinfo is None else event.start_at
            minutes = max(0, int((start_at.astimezone(timezone.utc) - now).total_seconds() // 60))
            timing = "starts within the hour" if minutes <= 60 else "is coming up in the next 24 hours"
            calendar_label = f" on {event.calendar_name}" if event.calendar_name else ""
            try:
                event_time = "all day" if event.all_day else start_at.astimezone(ZoneInfo(settings.timezone)).strftime("%a %d %b at %I:%M %p").lstrip("0")
            except Exception:
                event_time = start_at.astimezone(timezone.utc).strftime("%a %d %b at %I:%M %p").lstrip("0")
            nudge = Nudge(title=f"Coming up: {event.title}",
                          message=f"{event.title}{calendar_label} {timing} ({event_time}). Check the synced Starship calendar for details.",
                          kind="calendar_event", source_key=key)
            session.add(nudge)
            session.flush()
            if nudge.id is not None:
                new_nudge_ids.append(nudge.id)
            count += 1

        # Wind-down (the Observatory): Marcus's own reminder at the time he set. Inside the budget, never in quiet hours;
        # calm mode doesn't hold it back because it isn't the crew.
        if count < settings.max_per_day and not in_quiet_hours(now, settings) and week_load.winddown_due(session, now):
            key = f"winddown-{local_today.isoformat()}"
            if session.exec(select(Nudge).where(Nudge.source_key == key)).first() is None:
                routine = week_load.winddown_json(session)["routine"]
                nudge = Nudge(title="Time to wind down",
                              message=(f"Start {routine['title']} when you're ready, and put the screen away." if routine
                                       else "Screens away soon. Tomorrow's sorted."),
                              kind="wind_down", source_key=key, room="observatory")
                session.add(nudge)
                session.flush()
                if nudge.id is not None:
                    new_nudge_ids.append(nudge.id)
                count += 1

        members = list(session.exec(select(CrewMember).where(CrewMember.active.is_(True)).order_by(CrewMember.id)).all())
        if members:
            offset = local_today.toordinal() % len(members)
            members = members[offset:] + members[:offset]
        # Two deliberate check-in windows make the cadence predictable while
        # keeping quiet hours in control. A separate source key prevents the
        # evening review from being deduplicated against the morning one.
        # Calm mode (the Observatory) quiets the whole crew, like quiet hours do.
        crew_quiet = in_quiet_hours(now, settings) or observatory.is_calm(session, now)
        # The Cook's one optional evening question (the Kitchen): only if Marcus switched it on, and the Cook is crew,
        # so calm mode and quiet hours hold it back like any crew message.
        if count < settings.max_per_day and not crew_quiet and kitchen.evening_check_due(session, now):
            key = f"kitchen-evening-{local_today.isoformat()}"
            if session.exec(select(Nudge).where(Nudge.source_key == key)).first() is None:
                cook = session.exec(select(CrewMember).where(CrewMember.seat == "cook", CrewMember.active.is_(True))).first()
                budget = kitchen.gauge(session, local_today)
                nudge = Nudge(title="Log dinner?", message=f"A quick add is fine. {budget['words'].rstrip('.')}.",
                              kind="kitchen_evening", source_key=key, room="kitchen",
                              crew_member_id=cook.id if cook else None, source=f"crew:{cook.name}" if cook else "rule:kitchen")
                session.add(nudge)
                session.flush()
                if nudge.id is not None:
                    new_nudge_ids.append(nudge.id)
                count += 1
        # The Steward (the Quarters): one morning mention of life admin that starts pressing today, inside the budget.
        if local_now.hour >= 8 and count < settings.max_per_day and not crew_quiet:
            key = f"quarters-pressing-{local_today.isoformat()}"
            fresh = quarters.starting_today(session, local_today)
            if fresh and session.exec(select(Nudge).where(Nudge.source_key == key)).first() is None:
                steward = session.exec(select(CrewMember).where(CrewMember.seat == "steward", CrewMember.active.is_(True))).first()
                if steward is not None:
                    names = ", ".join(f"{row['title']} ({quarters._soft(row['when'])})" for row in fresh[:3])
                    message = f"On the list now: {names}. It's in the Quarters when you're ready."
                    nudge = Nudge(title=f"{steward.name}: the Quarters", message=message, kind="follow_up", source_key=key,
                                  room="quarters", crew_member_id=steward.id, source=f"crew:{steward.name}")
                    session.add(nudge)
                    crew_life.post_crew_message(session, steward, message, kind="follow_up")
                    session.flush()
                    if nudge.id is not None:
                        new_nudge_ids.append(nudge.id)
                    count += 1
        if local_now.hour >= 10 and count < settings.max_per_day and not crew_quiet:
            for nudge in proactive.follow_ups(session, local_today, budget=min(2, settings.max_per_day - count)):
                if nudge.id is not None:
                    new_nudge_ids.append(nudge.id)
                    count += 1
        # Save reminders before any model call below. An open SQLite write
        # transaction during a slow model request blocks every app write.
        session.commit()
        # The crew's rhythm: a morning and evening look, plus one surprise look at a random time in between.
        # Each member speaks only if they have something; several at once become a Main Chat huddle.
        if count < settings.max_per_day and not crew_quiet:
            round_name = crew_rhythm.due_round(session, local_now)
            if round_name:
                for nudge in await crew_rhythm.run_round(session, round_name, local_now, settings.max_per_day - count):
                    if nudge.id is not None:
                        new_nudge_ids.append(nudge.id)
                        count += 1
        # Between rounds, only things that can't wait (due today or tomorrow, booked tomorrow) get their own message.
        if count < settings.max_per_day and not crew_quiet:
            due = crew_moments.next_check_in(session, members, local_now, min_weight=crew_rhythm.URGENT_WEIGHT)
            if due is not None:
                nudge = await crew_moments.check_in(session, *due)
                if nudge and nudge.id is not None:
                    new_nudge_ids.append(nudge.id)
                    count += 1

        session.commit()
        if weekly_review.is_due(local_now):
            key = f"weekly-review-{weekly_review.week_key(local_today)}"
            if session.exec(select(Nudge).where(Nudge.source_key == key)).first() is None:
                try:
                    review = await weekly_review.generate(session, end_day=local_today)
                    content = json.loads(review.content)
                    nudge = Nudge(title="Your week, honestly", message=f"{content['note']}\n\n{content['decision']}", kind="weekly_review",
                                  crew_member_id=content.get("author_id"), source_key=key)
                    session.add(nudge)
                    session.flush()
                    if nudge.id is not None:
                        new_nudge_ids.append(nudge.id)
                except Exception:
                    session.rollback()
                    log.exception("Weekly review generation failed")
                session.commit()
        due = list(session.exec(select(Meeting).where(Meeting.status == "scheduled")).all())
        due = [meeting for meeting in due if _as_utc(meeting.scheduled_at) <= now]
        for meeting in due:
            try:
                await run_meeting(session, meeting, scheduled=True)
                new_nudge_ids.extend(item.id for item in session.exec(select(Nudge).where(
                    Nudge.kind == "meeting", Nudge.created_at >= now - timedelta(minutes=2)
                )).all() if item.id is not None)
            except Exception:
                session.rollback()
                log.exception("Scheduled meeting %s failed", meeting.id)
        if local_now.hour >= 8:
            session.commit()
            try:
                briefing = await daily_briefings.create_daily_briefing(session, day=local_today)
                if daily_briefings.notes_pending(briefing):
                    briefing = await daily_briefings.create_daily_briefing(session, day=local_today, force=True)
                key = f"daily-briefing-{local_today.isoformat()}"
                if session.exec(select(Nudge).where(Nudge.source_key == key)).first() is None and count < settings.max_per_day:
                    content = json.loads(briefing.content)
                    nudge = Nudge(
                        title="Today's Starship briefing is ready",
                        message=f"{content.get('summary', 'Your daily briefing is ready.')} Open Starship to read today's crew notes and priorities.",
                        kind="daily_briefing", source_key=key,
                    )
                    session.add(nudge)
                    session.flush()
                    if nudge.id is not None:
                        new_nudge_ids.append(nudge.id)
            except Exception:
                log.exception("Daily briefing generation failed")
        session.commit()

    with Session(engine) as session:
        settings = settings_for(session)
        quiet = in_quiet_hours(now, settings)
        calm = observatory.is_calm(session, now)
        crew_ids = {row.id for row in session.exec(select(Nudge).where(Nudge.id.in_(new_nudge_ids), Nudge.crew_member_id.is_not(None))).all()} if calm else set()
    if not quiet:
        # New nudges can be pushed immediately; also retry pending reminders after quiet time.
        # In calm mode only Marcus's own reminders go out; the crew's wait until it ends.
        for nudge_id in set(new_nudge_ids) - crew_ids:
            await deliver_nudge(nudge_id)
        if not calm:
            await deliver_pending()


async def calendar_sync_job() -> None:
    """Keep the cached iCloud calendar fresh so free time, planning and clash checks stay accurate."""
    from . import calendar_service
    if not calendar_service.configured():
        return
    with Session(engine) as session:
        try:
            result = await calendar_service.sync_cached_calendar(session)
            log.info("Calendar synced automatically (%s events)", result["events"])
        except Exception as exc:
            session.rollback()
            log.warning("Automatic calendar sync failed (%s)", type(exc).__name__)


def start_scheduler() -> None:
    if not scheduler.running:
        scheduler.add_job(scheduler_tick, "interval", minutes=1, id="starship-tick",
                          replace_existing=True, max_instances=1, coalesce=True)
        # Hourly, plus once shortly after startup.
        scheduler.add_job(calendar_sync_job, "interval", minutes=60, id="calendar-sync", replace_existing=True,
                          max_instances=1, coalesce=True, next_run_time=datetime.now(timezone.utc) + timedelta(minutes=1))
        from .wardrobe_tagging import tagging_job
        # The Stylist tags new clothes photos in the background (a few at a time, inside the Claude caps).
        scheduler.add_job(tagging_job, "interval", minutes=15, id="wardrobe-tagging", replace_existing=True,
                          max_instances=1, coalesce=True)
        from .kitchen_photo import reading_job
        # The Cook reads meal photos that waited for room in the caps.
        scheduler.add_job(reading_job, "interval", minutes=15, id="kitchen-photos", replace_existing=True,
                          max_instances=1, coalesce=True)
        from .weather import refresh_job
        # Melbourne's forecast, fetched early each morning (see reschedule_backup) and topped up hourly while stale.
        scheduler.add_job(refresh_job, "interval", minutes=60, id="weather-refresh", replace_existing=True,
                          max_instances=1, coalesce=True, next_run_time=datetime.now(timezone.utc) + timedelta(minutes=2))
        with Session(engine) as session:
            settings = settings_for(session)
        reschedule_backup(settings.timezone)
        scheduler.start()


def stop_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)


def reschedule_backup(timezone_name: str) -> None:
    try:
        backup_timezone = ZoneInfo(timezone_name)
    except Exception:
        backup_timezone = ZoneInfo("Australia/Melbourne")
    scheduler.add_job(backup_database, CronTrigger(hour=3, minute=0, timezone=backup_timezone),
                      id="daily-database-backup", replace_existing=True)
    from .weather import morning_job
    scheduler.add_job(morning_job, CronTrigger(hour=5, minute=30, timezone=backup_timezone),
                      id="weather-morning", replace_existing=True)
    from .rec import releases_job
    # The Rec Room's release tracker, once a day (only with Marcus's own TMDB/RAWG keys).
    scheduler.add_job(releases_job, CronTrigger(hour=6, minute=15, timezone=backup_timezone),
                      id="rec-releases", replace_existing=True)
    from .library import practice_job
    # The Library's quiet practice rule: at most one ghost block a day, for the skill furthest behind.
    scheduler.add_job(practice_job, CronTrigger(hour=6, minute=20, timezone=backup_timezone),
                      id="library-practice", replace_existing=True)
    from .rewards import rewards_job
    # Trophies and badges from plain rules, so new ones are waiting before he opens the trophy room.
    scheduler.add_job(rewards_job, CronTrigger(hour="7-22/3", minute=5, timezone=backup_timezone),
                      id="rewards-check", replace_existing=True)
