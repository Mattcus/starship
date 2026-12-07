"""The Library for the iPhone app (Phase 5, slice H). Every write is Marcus's own tap and safe to repeat from the offline
queue. Asking Iris for a checklist runs in the background and arrives as an approval card in his chat with her."""
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session

from ... import library
from ...models import LearnItem, PracticeLog, SkillLevel
from ..common import session_dep
from .auth import require_device

router = APIRouter(dependencies=[Depends(require_device)])


class SkillIn(BaseModel):
    id: int | None = None
    client_id: str = Field(default="", max_length=120)
    title: str = Field(default="", max_length=120)
    area: str = Field(default="", max_length=60)
    why: str = Field(default="", max_length=300)
    minutes_week: int = 60
    notes: str = Field(default="", max_length=1000)


class StepIn(BaseModel):
    id: int | None = None
    client_id: str = Field(default="", max_length=120)
    skill: str = Field(default="", max_length=120)  # the skill's id or client id, when adding
    level: int = 1
    title: str = Field(default="", max_length=200)
    done: bool = False


class TickIn(BaseModel):
    done: bool


class PracticeIn(BaseModel):
    id: int | None = None
    client_id: str = Field(default="", max_length=120)
    skill: str = Field(default="", max_length=120)
    on: str | None = None
    minutes: int = 30
    note: str = Field(default="", max_length=300)


class LearnIn(BaseModel):
    id: int | None = None
    client_id: str = Field(default="", max_length=120)
    skill: str | None = Field(default=None, max_length=120)
    kind: str = Field(default="course", max_length=20)
    title: str = Field(default="", max_length=200)
    link: str = Field(default="", max_length=500)
    status: str = Field(default="want", max_length=20)
    percent: int | None = None
    notes: str = Field(default="", max_length=1000)


class FindTimeIn(BaseModel):
    minutes: int | None = None


def _skill(session: Session, key: str):
    row = library.find_skill(session, key)
    if row is None:
        raise HTTPException(404, "Not found")
    return row


def _row(session: Session, model, key: str):
    row = library._find(session, model, key)
    if row is None:
        raise HTTPException(404, "Not found")
    return row


def _save(fn, session: Session, body: BaseModel):
    try:
        return fn(session, body.model_dump())
    except LookupError as error:
        raise HTTPException(404, str(error))
    except ValueError as error:
        raise HTTPException(422, str(error))


@router.get("/api/v2/library")
def library_screen(session: Session = Depends(session_dep)) -> dict:
    library.seed(session)
    return library.screen(session)


@router.put("/api/v2/library/skills")
def save_skill(body: SkillIn, session: Session = Depends(session_dep)) -> dict:
    row = _save(library.save_skill, session, body)
    now = library._now()
    return library.skill_json(session, row, library._today(session, now), now)


@router.put("/api/v2/library/steps")
def save_step(body: StepIn, session: Session = Depends(session_dep)) -> dict:
    return library.step_json(_save(library.save_step, session, body))


@router.post("/api/v2/library/steps/{key}/tick")
def tick_step(key: str, body: TickIn, session: Session = Depends(session_dep)) -> dict:
    skill = library.tick_step(session, _row(session, SkillLevel, key), body.done)
    return {"skill_id": skill.id, "level": skill.level}


@router.put("/api/v2/library/practice")
def log_practice(body: PracticeIn, session: Session = Depends(session_dep)) -> dict:
    row = _save(library.log_practice, session, body)
    return {"id": row.id, "client_id": row.client_id, "on": row.on.isoformat(), "minutes": row.minutes, "note": row.note}


@router.put("/api/v2/library/learning")
def save_learn(body: LearnIn, session: Session = Depends(session_dep)) -> dict:
    return library.learn_json(_save(library.save_learn, session, body))


@router.post("/api/v2/library/skills/{key}/ask-iris")
def ask_iris(key: str, tasks: BackgroundTasks, session: Session = Depends(session_dep)) -> dict:
    """Iris writes the level checklist in the background; it arrives as an approval card in his chat with her."""
    skill = _skill(session, key)
    member = library.librarian(session)
    if member is None:
        raise HTTPException(409, "There's no Librarian aboard yet")
    if library.checklist_state(session, skill, library.steps(session, skill.id)) == "waiting":
        return {"asked": False, "why": "Her checklist is already waiting in your chat"}
    tasks.add_task(library.write_checklist, skill.id)
    return {"asked": True, "librarian": {"id": member.id, "name": member.name}}


@router.post("/api/v2/library/skills/{key}/find-time")
def find_time(key: str, body: FindTimeIn | None = None, session: Session = Depends(session_dep)) -> dict:
    block = library.offer_practice(session, _skill(session, key), minutes=body.minutes if body else None)
    if block is None:
        return {"found": False}
    return {"found": True, "id": block.id, "start_at": library._aware(block.start_at).isoformat(),
            "end_at": library._aware(block.end_at).isoformat(), "status": block.status}


@router.delete("/api/v2/library/{kind}/{key}")
def remove(kind: str, key: str, session: Session = Depends(session_dep)) -> dict:
    if kind == "skills":
        row = library.find_skill(session, key)
        if row is not None:
            library.remove_skill(session, row)
    elif kind in ("steps", "practice", "learning"):
        model = {"steps": SkillLevel, "practice": PracticeLog, "learning": LearnItem}[kind]
        row = library._find(session, model, key)
        if row is not None and not row.archived:
            {"steps": library.remove_step, "practice": library.remove_practice, "learning": library.remove_learn}[kind](session, row)
    else:
        raise HTTPException(404, "Not found")
    return {"ok": True}
