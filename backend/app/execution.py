"""Deterministic execution dashboard data built only from current Starship records."""
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlmodel import Session, select

from .models import CalendarEvent, CalendarSyncStatus, Opportunity, Project, ProjectTask, ProposedBlock
from . import calendar_service, notifications


PRIORITY = {"high": 3, "medium": 2, "low": 1}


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
    next_events = list(session.exec(select(CalendarEvent).where(CalendarEvent.start_at >= now)
                         .order_by(CalendarEvent.start_at).limit(1)).all())
    proposed = list(session.exec(select(ProposedBlock).where(ProposedBlock.status == "proposed",
                            ProposedBlock.end_at >= now, ProposedBlock.start_at < now + timedelta(days=1))).all())
    sync_state = session.get(CalendarSyncStatus, 1)
    latest_sync = sync_state.synced_at if sync_state else session.exec(select(CalendarEvent.synced_at).order_by(CalendarEvent.synced_at.desc()).limit(1)).first()
    normalized_sync = latest_sync.replace(tzinfo=timezone.utc) if latest_sync and latest_sync.tzinfo is None else latest_sync
    calendar_fresh = bool(normalized_sync and (now - normalized_sync).total_seconds() <= 24 * 3600)
    available_minutes = None
    if calendar_fresh:
        hours = calendar_service.working_hours()
        zone = ZoneInfo(hours["timezone"])
        local_now = now.astimezone(zone)
        start_clock, end_clock = time.fromisoformat(hours["start"]), time.fromisoformat(hours["end"])
        if local_now.isoweekday() in hours["days"] and local_now.time().replace(tzinfo=None) >= end_clock:
            available_minutes = 0
        elif local_now.isoweekday() in hours["days"]:
            window_start = max(local_now, datetime.combine(local_now.date(), start_clock, tzinfo=zone))
            window_end = datetime.combine(local_now.date(), end_clock, tzinfo=zone)
            occupied = []
            busy_events = [event for event in events if calendar_service.all_day_events_block() or not event.all_day]
            for row in [*busy_events, *proposed]:
                row_start = row.start_at.replace(tzinfo=timezone.utc) if row.start_at.tzinfo is None else row.start_at
                row_end = row.end_at.replace(tzinfo=timezone.utc) if row.end_at.tzinfo is None else row.end_at
                left, right = max(window_start, row_start.astimezone(zone)), min(window_end, row_end.astimezone(zone))
                if right > left:
                    occupied.append((left, right))
            occupied.sort(key=lambda pair: pair[0])
            busy_minutes = 0
            cursor = window_start
            for left, right in occupied:
                left = max(left, cursor)
                if right > left:
                    busy_minutes += int((right - left).total_seconds() // 60)
                    cursor = right
            available_minutes = max(0, int((window_end - window_start).total_seconds() // 60) - busy_minutes)
    items = []
    for event in events:
        event_start = event.start_at.replace(tzinfo=timezone.utc) if event.start_at.tzinfo is None else event.start_at
        days = (event_start.astimezone(ZoneInfo(settings.timezone)).date() - today).days
        if days <= 2:
            hours_until = max(0, (event_start - now).total_seconds() / 3600)
            local_start = event_start.astimezone(ZoneInfo(settings.timezone))
            when = "all day" if event.all_day else local_start.strftime("%a %d %b · %-I:%M %p")
            items.append({"kind": "calendar", "title": f"Prepare for {event.title}", "detail": f"Calendar · {when}",
                          "priority": 120 - hours_until * 4, "date": max(local_start.date(), today).isoformat()})
    for opportunity in opportunities:
        if opportunity.deadline and opportunity.deadline >= today:
            days = (opportunity.deadline - today).days
            if days <= 14:
                next_action = opportunity.recommended_next_action or "Review the source and decide"
                items.append({"kind": "opportunity", "title": opportunity.title, "detail": f"Closes {opportunity.deadline:%a %d %b} · {next_action[:110]}{'…' if len(next_action) > 110 else ''}", "priority": 90 - days + (opportunity.opportunity_fit_score or 0) / 10, "date": opportunity.deadline.isoformat()})
    for task in tasks:
        project = project_by_id.get(task.project_id) or session.get(Project, task.project_id)
        if not project or project.status not in {"active", "blocked"}:
            continue
        days = (task.due_date - today).days if task.due_date else None
        urgency = 70 if days is not None and days <= 0 else 55 - days if days is not None else 0
        score = urgency + PRIORITY.get(project.priority, 1) * 8 + (10 if task.status == "in_progress" else 0) - (25 if task.status == "blocked" else 0)
        items.append({"kind": "task", "title": task.title, "detail": f"{project.title} · {project.priority} priority" + (f" · due {task.due_date}" if task.due_date else ""), "priority": score, "date": task.due_date.isoformat() if task.due_date else None, "project_id": project.id})
    items.sort(key=lambda item: (-item["priority"], item.get("date") or "9999-12-31", item["title"]))
    zone = ZoneInfo(settings.timezone)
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
        if project and project.status == "active" and task.status != "blocked" and task.due_date and task.due_date >= today:
            due = datetime.combine(task.due_date, time.min, tzinfo=zone)
            candidates.append((due, {"kind": "deadline", "title": task.title,
                "detail": f"Task deadline · {project.title} · {task.due_date.isoformat()}",
                "date": task.due_date.isoformat(), "project_id": project.id}))
    for opportunity in opportunities:
        if opportunity.deadline and opportunity.deadline >= today:
            due = datetime.combine(opportunity.deadline, time.min, tzinfo=zone)
            candidates.append((due, {"kind": "opportunity_deadline", "title": opportunity.title,
                "detail": f"Opportunity deadline · {opportunity.deadline.isoformat()}",
                "date": opportunity.deadline.isoformat()}))
    immediate_next = min(candidates, key=lambda item: item[0])[1] if candidates else None
    work_candidates = [(task, project_by_id.get(task.project_id)) for task in tasks]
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
            "detail": f"{project.title} · {project.priority} priority" + (f" · due {task.due_date}" if task.due_date else ""),
            "date": task.due_date.isoformat() if task.due_date else None, "project_id": project.id}
    else:
        suggested_project = min((project for project in projects if project.status == "active"),
                                key=lambda project: -PRIORITY.get(project.priority, 1), default=None)
        work_suggestion = ({"kind": "task", "title": f"Choose the next step for {suggested_project.title}",
                            "detail": f"{suggested_project.priority.title()} priority · no open tasks recorded",
                            "date": None, "project_id": suggested_project.id}
                           if suggested_project else None)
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
