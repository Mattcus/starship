"""The Studio for the iPhone app: project detail, and adding, editing, reordering and ticking missions and steps.

Every write is safe to repeat from the offline queue.
"""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session

from ... import studio
from ...models import MissionStep, Project, ProjectTask
from ..common import session_dep
from .auth import require_device

router = APIRouter(dependencies=[Depends(require_device)])


class NewItem(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    client_id: str = Field(default="", max_length=80)
    due_date: date | None = None


class MissionChange(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=240)
    status: str | None = None
    description: str | None = Field(default=None, max_length=4000)
    due_date: date | None = None
    clear_due_date: bool = False


class StepChange(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=240)
    done: bool | None = None


class Order(BaseModel):
    ids: list[int] = Field(max_length=500)


def _project(session: Session, project_id: int) -> Project:
    project = session.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "Project not found")
    return project


def _mission(session: Session, mission_id: int) -> ProjectTask:
    task = session.get(ProjectTask, mission_id)
    if task is None:
        raise HTTPException(404, "Mission not found")
    return task


def _step(session: Session, step_id: int) -> MissionStep:
    step = session.get(MissionStep, step_id)
    if step is None:
        raise HTTPException(404, "Step not found")
    return step


@router.get("/api/v2/projects/{project_id}")
def get_project(project_id: int, session: Session = Depends(session_dep)):
    return studio.project_detail(session, _project(session, project_id))


@router.post("/api/v2/projects/{project_id}/missions", status_code=201)
def add_mission(project_id: int, body: NewItem, session: Session = Depends(session_dep)):
    task = studio.add_mission(session, _project(session, project_id), body.title, body.client_id, body.due_date)
    return studio.mission_json(task, [])


@router.put("/api/v2/projects/{project_id}/missions/order")
def order_missions(project_id: int, body: Order, session: Session = Depends(session_dep)):
    project = _project(session, project_id)
    studio.order_missions(session, project, body.ids)
    return studio.project_detail(session, project)


@router.patch("/api/v2/missions/{mission_id}")
def edit_mission(mission_id: int, body: MissionChange, session: Session = Depends(session_dep)):
    task = _mission(session, mission_id)
    changes = body.model_dump(exclude_none=True, exclude={"clear_due_date"})
    if body.clear_due_date:
        changes["due_date"] = None
    try:
        task = studio.edit_mission(session, task, changes)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return studio.mission_json(task, [])


@router.post("/api/v2/missions/{mission_id}/steps", status_code=201)
def add_step(mission_id: int, body: NewItem, session: Session = Depends(session_dep)):
    return studio.step_json(studio.add_step(session, _mission(session, mission_id), body.title, body.client_id))


@router.put("/api/v2/missions/{mission_id}/steps/order")
def order_steps(mission_id: int, body: Order, session: Session = Depends(session_dep)):
    task = _mission(session, mission_id)
    studio.order_steps(session, task, body.ids)
    return {"ok": True}


@router.patch("/api/v2/steps/{step_id}")
def edit_step(step_id: int, body: StepChange, session: Session = Depends(session_dep)):
    try:
        step = studio.edit_step(session, _step(session, step_id), body.title, body.done)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return studio.step_json(step)


@router.get("/api/v2/studio/nudge")
def studio_nudge(session: Session = Depends(session_dep)):
    return {"nudge": studio.nothing_scheduled(session)}
