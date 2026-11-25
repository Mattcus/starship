"""Quests, missions and steps: the quest log, objectives, sessions and checklists."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from .. import quests, tools
from ..models import MissionStep, Project, ProjectTask
from .common import require_auth, session_dep

router = APIRouter(dependencies=[Depends(require_auth)])


class ActiveRequest(BaseModel):
    active: bool


class PlaceRequest(BaseModel):
    parent_id: int | None = None
    quest_type: str | None = None


class SessionRequest(BaseModel):
    minutes: int = Field(ge=5, le=16 * 60)


class StepRequest(BaseModel):
    title: str = Field(min_length=1, max_length=240)


class StepChange(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=240)
    done: bool | None = None


def _quest(session: Session, quest_id: int) -> Project:
    quest = session.get(Project, quest_id)
    if quest is None:
        raise HTTPException(404, "Quest not found")
    return quest


def _mission(session: Session, task_id: int) -> ProjectTask:
    task = session.get(ProjectTask, task_id)
    if task is None:
        raise HTTPException(404, "Mission not found")
    return task


@router.get("/api/quests")
def quest_log(session: Session = Depends(session_dep)):
    return quests.summary(session)


@router.get("/api/quests/board")
def quest_board(session: Session = Depends(session_dep)):
    return quests.board(session)


@router.post("/api/quests/{quest_id}/active")
def set_active(quest_id: int, body: ActiveRequest, session: Session = Depends(session_dep)):
    tools.update_project(session, _quest(session, quest_id).id, {"quest_active": body.active})
    return quests.board(session)


@router.post("/api/quests/{quest_id}/place")
def place_quest(quest_id: int, body: PlaceRequest, session: Session = Depends(session_dep)):
    """Move a quest inside another, or to the top level, and set whether it's a main or side quest."""
    _quest(session, quest_id)
    changes = {}
    if "parent_id" in body.model_fields_set:
        if body.parent_id is not None:
            _quest(session, body.parent_id)
        if quests.would_loop(quests.Log(session), quest_id, body.parent_id):
            raise HTTPException(422, "A quest can't sit inside itself or one of its own sub-quests.")
        changes["parent_id"] = body.parent_id
    if body.quest_type is not None:
        if body.quest_type not in {"main", "side"}:
            raise HTTPException(422, "A quest is either main or side.")
        changes["quest_type"] = body.quest_type
    tools.update_project(session, quest_id, changes)
    return quests.summary(session)


@router.post("/api/project-tasks/{task_id}/pin")
def pin_mission(task_id: int, session: Session = Depends(session_dep)):
    """Make this mission its quest's objective, or unpin it if it already is."""
    task = _mission(session, task_id)
    quest = _quest(session, task.project_id)
    tools.update_project(session, quest.id, {"pinned_task_id": None if quest.pinned_task_id == task.id else task.id})
    return quests.board(session)


@router.post("/api/project-tasks/{task_id}/session", response_model=ProjectTask)
def log_mission_session(task_id: int, body: SessionRequest, session: Session = Depends(session_dep)):
    return quests.log_session(session, _mission(session, task_id), body.minutes)


@router.get("/api/projects/{quest_id}/steps")
def quest_steps(quest_id: int, session: Session = Depends(session_dep)):
    """Every step for this quest's missions, in one request."""
    task_ids = session.exec(select(ProjectTask.id).where(ProjectTask.project_id == _quest(session, quest_id).id)).all()
    if not task_ids:
        return []
    return session.exec(select(MissionStep).where(MissionStep.task_id.in_(task_ids)).order_by(MissionStep.position, MissionStep.id)).all()


@router.post("/api/project-tasks/{task_id}/steps", response_model=MissionStep, status_code=201)
def add_step(task_id: int, body: StepRequest, session: Session = Depends(session_dep)):
    task = _mission(session, task_id)
    last = session.exec(select(MissionStep.position).where(MissionStep.task_id == task.id).order_by(MissionStep.position.desc())).first()
    step = MissionStep(task_id=task.id, title=body.title.strip(), position=(last or 0) + 1)
    session.add(step)
    session.commit()
    session.refresh(step)
    return step


@router.patch("/api/mission-steps/{step_id}", response_model=MissionStep)
def edit_step(step_id: int, body: StepChange, session: Session = Depends(session_dep)):
    step = session.get(MissionStep, step_id)
    if step is None:
        raise HTTPException(404, "Step not found")
    if body.title is not None:
        step.title = body.title.strip()
    if body.done is not None:
        step.done = body.done
        # Ticking a step means the mission has started.
        task = session.get(ProjectTask, step.task_id)
        if body.done and task and task.status == "todo":
            tools.update_project_task(session, task.id, {"status": "in_progress"})
    session.add(step)
    session.commit()
    session.refresh(step)
    return step


@router.delete("/api/mission-steps/{step_id}", status_code=204)
def delete_step(step_id: int, session: Session = Depends(session_dep)):
    step = session.get(MissionStep, step_id)
    if step is None:
        raise HTTPException(404, "Step not found")
    session.delete(step)
    session.commit()


@router.get("/api/now")
def right_now(session: Session = Depends(session_dep)):
    """What to do right now, from the calendar, the time of day and the quests."""
    from .. import now
    return now.context(session)


@router.get("/api/suggestions")
def list_suggestions(session: Session = Depends(session_dep)):
    from .. import suggestions
    return suggestions.build(session)


@router.post("/api/suggestions/{key}/later")
def suggestion_later(key: str, session: Session = Depends(session_dep)):
    from .. import suggestions
    suggestions.later(session, key)
    return suggestions.build(session)
