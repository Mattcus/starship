"""Projects routes."""
import os
import asyncio
import hmac
import json
import logging
import secrets
import time
from pathlib import Path
from typing import Generator



from datetime import date, datetime, timedelta, timezone
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlmodel import Session, select
from starlette.middleware.sessions import SessionMiddleware

from ..db import engine, init_db
from ..models import CalendarEvent, CalendarSyncStatus, Contact, CrewMember, DailyBriefing, FinancialProfile, ReceivedIncome, Meeting, Memory, Nudge, NotificationSettings, Opportunity, OpportunitySource, Project, ProjectTask, ProposedBlock, ProactiveReview, PushSubscription, TeamChatMessage, UserProfile
from .. import runtime, tools
from .. import ai, crew_chat
from ..models import ChatMessage
from .. import team_chat
from .. import calendar_service, deep_reasoning, meetings, notifications, opportunity_service, opportunity_intelligence, scheduler, daily_briefings, execution
from fastapi import APIRouter

from .common import *  # noqa: F401,F403

router = APIRouter()


@router.get("/api/projects", response_model=list[Project], dependencies=[Depends(require_auth)])
def projects(session: Session = Depends(session_dep)):
    return tools.list_projects(session)


@router.post("/api/projects", response_model=Project, status_code=201, dependencies=[Depends(require_auth)])
def add_project(project: Project, session: Session = Depends(session_dep)):
    project.id = None
    return tools.create_project(session, project)


@router.get("/api/projects/{project_id}", response_model=Project, dependencies=[Depends(require_auth)])
def project_detail(project_id: int, session: Session = Depends(session_dep)):
    project = tools.get_project(session, project_id)
    if project is None:
        raise HTTPException(404, "Project not found")
    return project


@router.patch("/api/projects/{project_id}", response_model=Project, dependencies=[Depends(require_auth)])
def edit_project(project_id: int, changes: dict, session: Session = Depends(session_dep)):
    try:
        project = tools.update_project(session, project_id, changes)
    except ValueError as exc:
        raise HTTPException(422, "Deadline must be a valid date in YYYY-MM-DD format") from exc
    if project is None:
        raise HTTPException(404, "Project not found")
    return project


@router.get("/api/projects/{project_id}/tasks", response_model=list[ProjectTask], dependencies=[Depends(require_auth)])
def project_tasks(project_id: int, session: Session = Depends(session_dep)):
    if tools.get_project(session, project_id) is None:
        raise HTTPException(404, "Project not found")
    return tools.list_project_tasks(session, project_id)


@router.post("/api/projects/{project_id}/tasks", response_model=ProjectTask, status_code=201, dependencies=[Depends(require_auth)])
def add_project_task(project_id: int, body: ProjectTaskRequest, session: Session = Depends(session_dep)):
    if body.status not in {"todo", "in_progress", "blocked", "done"}:
        raise HTTPException(422, "Unsupported task status")
    if body.kind not in {"", "work", "ongoing", "fixed"}:
        raise HTTPException(422, "A mission is one-off, ongoing or a booked date")
    try:
        return tools.create_project_task(session, project_id, ProjectTask(**body.model_dump()), source="user")
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.patch("/api/project-tasks/{task_id}", response_model=ProjectTask, dependencies=[Depends(require_auth)])
def edit_project_task(task_id: int, changes: dict, session: Session = Depends(session_dep)):
    if "status" in changes and changes["status"] not in {"todo", "in_progress", "blocked", "done"}:
        raise HTTPException(422, "Unsupported task status")
    try:
        task = tools.update_project_task(session, task_id, changes)
    except ValueError as exc:
        raise HTTPException(422, "Due date must be a valid date in YYYY-MM-DD format") from exc
    if task is None:
        raise HTTPException(404, "Task not found")
    return task


@router.delete("/api/project-tasks/{task_id}", status_code=204, dependencies=[Depends(require_auth)])
def remove_project_task(task_id: int, session: Session = Depends(session_dep)):
    if not tools.delete_project_task(session, task_id):
        raise HTTPException(404, "Task not found")


@router.delete("/api/projects/{project_id}", status_code=204, dependencies=[Depends(require_auth)])
def remove_project(project_id: int, session: Session = Depends(session_dep)):
    if session.exec(select(ReceivedIncome).where(ReceivedIncome.project_id == project_id)).first():
        raise HTTPException(409, "This project has received-payment records. Remove those records first if you really want to delete the project.")
    if not tools.delete_project(session, project_id):
        raise HTTPException(404, "Project not found")



@router.get("/api/tasks", response_model=list[ProjectTask], dependencies=[Depends(require_auth)])
def all_tasks(session: Session = Depends(session_dep)):
    """Every task in one request (chat uses it to link task mentions)."""
    return [task for tasks in tools.tasks_by_project(session).values() for task in tasks]
