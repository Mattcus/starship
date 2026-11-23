"""Deterministic execution dashboard data built only from current Starship records."""
import re
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlmodel import Session, select

from .models import CalendarEvent, CalendarSyncStatus, Opportunity, Project, ProjectTask
from . import calendar_service, notifications, schedule


PRIORITY = {"main": 4, "high": 3, "medium": 2, "low": 1}
UNDATED_PER_PROJECT = 2


def finish_line(project: Project, tasks: list[ProjectTask]) -> dict:
    missing = []
    if project.type == "finite":
        if project.deadline_status == "unknown" and project.deadline is None:
            missing.append("Confirm a deadline, or confirm there is no deadline.")
        if project.deadline_status == "has_deadline" and project.deadline is None:
            missing.append("Add the confirmed deadline date.")
        if project.scope_status == "unknown":
            if tasks:
                missing.append("Confirm the task list describes the finish line, or mark the scope open-ended.")
            else:
                missing.append("Add finish tasks, or confirm the work is open-ended.")
        elif project.scope_status == "defined" and not tasks:
            missing.append("Add at least one finish-line task, or mark the scope open-ended.")
    elif project.scope_status == "unknown":
        missing.append("Describe the ongoing scope or cadence.")
    open_tasks = [task for task in tasks if task.status != "done"]
    undated = sum(1 for task in open_tasks if schedule.is_fixed(task) and not task.due_date)
    if undated:
        missing.insert(0, f"Add dates to {undated} fixed {'date' if undated == 1 else 'dates'}, so Starship can plan around them.")
    return {"project_id": project.id, "title": project.title, "status": project.status,
            "deadline_status": project.deadline_status, "scope_status": project.scope_status,
            "open_tasks": len(open_tasks), "completed_tasks": len(tasks) - len(open_tasks),
            "missing": missing, "complete": not missing}


def next_steps(session: Session, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    settings = notifications.settings_for(session)
    try:
        today = now.astimezone(ZoneInfo(settings.timezone)).date()
    except Exception:
        today = now.date()
    current_projects = list(session.exec(select(Project).where(Project.status != "done")).all())
    projects = [project for project in current_projects if project.status in {"active", "blocked"}]
    project_by_id = {p.id: p for p in projects}
    tasks = list(session.exec(select(ProjectTask).where(ProjectTask.status != "done")).all())
    opportunities = list(session.exec(select(Opportunity).where(Opportunity.pipeline_stage.not_in(["closed", "declined", "archived"]))).all())
    events = list(session.exec(select(CalendarEvent).where(CalendarEvent.end_at >= now,
                         CalendarEvent.start_at < now + timedelta(days=8)).order_by(CalendarEvent.start_at)).all())
    classifier = schedule.Classifier(session)
    upcoming = session.exec(select(CalendarEvent).where(CalendarEvent.start_at >= now, CalendarEvent.all_day.is_(False))
                            .order_by(CalendarEvent.start_at).limit(40)).all()
    next_events = [event for event in upcoming if classifier.role(event) == "project" or classifier.important(event)][:1]
    sync_state = session.get(CalendarSyncStatus, 1)
    latest_sync = sync_state.synced_at if sync_state else session.exec(select(CalendarEvent.synced_at).order_by(CalendarEvent.synced_at.desc()).limit(1)).first()
    normalized_sync = latest_sync.replace(tzinfo=timezone.utc) if latest_sync and latest_sync.tzinfo is None else latest_sync
    calendar_fresh = bool(normalized_sync and (now - normalized_sync).total_seconds() <= 24 * 3600)
    available = schedule.Availability(session, now, today + timedelta(days=15), classifier)
    available_minutes = available.free_minutes(today) if calendar_fresh else None
    zone = ZoneInfo(settings.timezone)
    work_tasks = [task for task in tasks if not schedule.is_fixed(task) and task.project_id in project_by_id]
    booked = schedule.bookings(available, work_tasks)
    items = []
    # Most events just happen. Only ones Marcus marked important need preparing for, and today's project sessions are worth seeing.
    for event in events:
        event_start = schedule.aware(event.start_at)
        local_start = event_start.astimezone(zone)
        days = (local_start.date() - today).days
        when = "all day" if event.all_day else local_start.strftime("%a %d %b · %-I:%M %p")
        if classifier.important(event) and days <= 2:
            hours_until = max(0, (event_start - now).total_seconds() / 3600)
            items.append({"kind": "calendar", "title": f"Prepare for {event.title}", "detail": f"Calendar · {when}",
                          "priority": 120 - hours_until * 4, "date": max(local_start.date(), today).isoformat()})
        elif days == 0 and not event.all_day and event_start >= now and classifier.role(event) == "project" and classifier.project_id(event):
            project = classifier.projects.get(classifier.project_id(event))
            items.append({"kind": "calendar", "title": event.title, "detail": f"Booked today · {local_start:%-I:%M %p}" + (f" · {project.title}" if project else ""),
                          "priority": 60, "date": today.isoformat(), "project_id": project.id if project else None})
    for task in tasks:
        project = project_by_id.get(task.project_id)
        if project and schedule.is_fixed(task) and task.due_date and 0 <= (task.due_date - today).days <= 2:
            clock = datetime.strptime(task.start_time, "%H:%M").strftime("%-I:%M %p") if re.fullmatch(r"\d\d:\d\d", task.start_time or "") else ""
            items.append({"kind": "booked", "title": task.title, "detail": project.title + (f" · {clock}" if clock else ""),
                          "priority": 100 - (task.due_date - today).days * 20, "date": task.due_date.isoformat(), "project_id": project.id})
    seen_opportunities = set()
    for opportunity in sorted(opportunities, key=lambda item: item.deadline or date.max):
        name = schedule.rule_key(opportunity.title)
        if opportunity.pipeline_stage in {"applied", "follow_up"} or name in seen_opportunities:
            continue
        if opportunity.deadline and opportunity.deadline >= today:
            days = (opportunity.deadline - today).days
            if days <= 14:
                seen_opportunities.add(name)
                hours = available.free_hours(today, opportunity.deadline)
                needed = opportunity.estimated_effort_hours
                short = bool(needed and hours < needed * .7)
                time_note = f"about {needed:g}h needed, {hours:g}h free · " if needed else ""
                next_action = opportunity.recommended_next_action or "Review the source and decide"
                items.append({"kind": "opportunity", "title": opportunity.title, "detail": f"Closes {opportunity.deadline:%a %d %b} · {time_note}{next_action[:90]}{'…' if len(next_action) > 90 else ''}",
                              "priority": 90 - days + (opportunity.opportunity_fit_score or 0) / 10 - (40 if short else 0), "date": opportunity.deadline.isoformat()})
    undated_seen: dict[int, int] = {}
    for task in sorted(work_tasks, key=lambda row: (0 if row.status == "in_progress" else 1, row.id or 0)):
        project = project_by_id[task.project_id]
        if not task.due_date:
            undated_seen[project.id] = undated_seen.get(project.id, 0) + 1
            if undated_seen[project.id] > UNDATED_PER_PROJECT:
                continue
        days = (task.due_date - today).days if task.due_date else None
        urgency = 70 if days is not None and days <= 0 else 55 - days if days is not None else 0
        score = urgency + PRIORITY.get(project.priority, 1) * 8 + (10 if task.status == "in_progress" else 0) - (25 if task.status == "blocked" else 0)
        session_event = booked.get(project.id, {}).get("covered", {}).get(task.id)
        label = "main focus" if project.priority == "main" else f"{project.priority} priority"
        detail = f"{project.title} · {label}" + (f" · due {task.due_date}" if task.due_date else "")
        if session_event:
            detail += f" · booked {schedule.aware(session_event.start_at).astimezone(zone):%a %-I:%M %p}"
        items.append({"kind": "task", "title": task.title, "detail": detail, "priority": score, "date": task.due_date.isoformat() if task.due_date else None, "project_id": project.id})
    items.sort(key=lambda item: (-item["priority"], item.get("date") or "9999-12-31", item["title"]))
    candidates = []
    for event in next_events:
        start = event.start_at.replace(tzinfo=timezone.utc) if event.start_at.tzinfo is None else event.start_at
        candidates.append((start, {"kind": "calendar", "title": event.title,
            "detail": start.astimezone(zone).strftime("%a %d %b · %-I:%M %p"), "date": start.isoformat()}))
    for project in current_projects:
        if project.status.lower() not in {"done", "complete", "completed", "archived"} and project.deadline and project.deadline >= today:
            due = datetime.combine(project.deadline, time.min, tzinfo=zone)
            candidates.append((due, {"kind": "deadline", "title": project.title,
                "detail": f"Project deadline · {project.deadline.isoformat()}", "date": project.deadline.isoformat(),
                "project_id": project.id}))
    for task in tasks:
        project = project_by_id.get(task.project_id)
        if project and project.status == "active" and task.status != "blocked" and task.due_date and task.due_date >= today and not schedule.is_fixed(task):
            due = datetime.combine(task.due_date, time.min, tzinfo=zone)
            candidates.append((due, {"kind": "deadline", "title": task.title,
                "detail": f"Task deadline · {project.title} · {task.due_date.isoformat()}",
                "date": task.due_date.isoformat(), "project_id": project.id}))
    for opportunity in opportunities:
        if opportunity.deadline and opportunity.deadline >= today and opportunity.pipeline_stage not in {"applied", "follow_up"}:
            due = datetime.combine(opportunity.deadline, time.min, tzinfo=zone)
            candidates.append((due, {"kind": "opportunity_deadline", "title": opportunity.title,
                "detail": f"Opportunity deadline · {opportunity.deadline.isoformat()}",
                "date": opportunity.deadline.isoformat()}))
    immediate_next = min(candidates, key=lambda item: item[0])[1] if candidates else None
    work_candidates = [(task, project_by_id.get(task.project_id)) for task in tasks if not schedule.is_fixed(task)]
    work_candidates = [(task, project) for task, project in work_candidates
                       if project and project.status == "active" and task.status != "blocked"]
    work_candidates.sort(key=lambda pair: (
        -PRIORITY.get(pair[1].priority, 1),
        0 if pair[0].status == "in_progress" else 1,
        pair[0].due_date or datetime.max.date(),
    ))
    if work_candidates:
        task, project = work_candidates[0]
        work_suggestion = {"kind": "task", "title": task.title,
            "detail": f"{project.title} · {'main focus' if project.priority == 'main' else project.priority + ' priority'}" + (f" · due {task.due_date}" if task.due_date else ""),
            "date": task.due_date.isoformat() if task.due_date else None, "project_id": project.id}
    else:
        suggested_project = min((project for project in projects if project.status == "active"),
                                key=lambda project: -PRIORITY.get(project.priority, 1), default=None)
        work_suggestion = ({"kind": "task", "title": f"Choose the next step for {suggested_project.title}",
                            "detail": f"{suggested_project.priority.title()} priority · no open tasks recorded",
                            "date": None, "project_id": suggested_project.id}
                           if suggested_project else None)
    # Active quests decide what to work on next. Without any, the suggestion above stands.
    from . import quests
    quest_board = quests.board(session, today)
    if quest_board["has_active"]:
        hero = quest_board["hero"]
        work_suggestion = ({"kind": "task", "title": hero["title"], "detail": " · ".join(part for part in (hero["quest_title"], hero["detail"]) if part),
                            "date": hero["due_date"], "project_id": hero["quest_id"]} if hero else None)
    all_tasks = session.exec(select(ProjectTask)).all()
    projects_finish = [finish_line(p, [task for task in all_tasks if task.project_id == p.id]) for p in current_projects]
    return {"generated_at": now.isoformat(), "calendar_fresh": calendar_fresh,
            "calendar_connected": calendar_service.configured(), "calendar_last_sync": latest_sync.isoformat() if latest_sync else None,
            "available_work_minutes_today": available_minutes,
            "immediate_next": immediate_next,
            "work_suggestion": work_suggestion,
            "items": [{k: v for k, v in item.items() if k != "priority"} for item in items[:8]],
            "finish_lines": projects_finish,
            "empty_state": not projects and not opportunities and not events}
