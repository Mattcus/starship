"""Habits, routines and search for the iPhone app. Every write is safe to repeat from the offline queue."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session

from ... import crew_life, habits, quarters, search
from ...models import Habit, Routine
from ..common import session_dep
from .auth import require_device

router = APIRouter(dependencies=[Depends(require_device)])


class Step(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    minutes: int = Field(default=0, ge=0, le=240)


class NewHabit(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    cadence: str = "daily"
    time_segment: str = "any"
    room: str = Field(default="", max_length=40)
    client_id: str = Field(default="", max_length=80)


class NewRoutine(NewHabit):
    time_segment: str = "morning"
    steps: list[Step] = Field(default_factory=list, max_length=40)
    child: str | int | None = None  # a child in the Quarters (id or client_id): the routine is theirs


class Change(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=160)
    cadence: str | None = None
    time_segment: str | None = None
    room: str | None = Field(default=None, max_length=40)
    active: bool | None = None
    position: int | None = None
    steps: list[Step] | None = Field(default=None, max_length=40)


class Day(BaseModel):
    done: bool = True
    minutes: int | None = Field(default=None, ge=0, le=600)


def _get(session: Session, model, item_id: int):
    item = session.get(model, item_id)
    if item is None:
        raise HTTPException(404, "Not found")
    return item


def _run(action):
    try:
        return action()
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/api/v2/habits")
def get_habits(session: Session = Depends(session_dep)):
    return habits.board(session)


@router.post("/api/v2/habits", status_code=201)
def add_habit(body: NewHabit, session: Session = Depends(session_dep)):
    habit = _run(lambda: habits.add_habit(session, body.title, body.cadence, body.time_segment, body.room, body.client_id))
    return habits.habit_json(session, habit, crew_life.local_today(session))


@router.patch("/api/v2/habits/{habit_id}")
def edit_habit(habit_id: int, body: Change, session: Session = Depends(session_dep)):
    habit = _get(session, Habit, habit_id)
    _run(lambda: habits.edit_habit(session, habit, body.model_dump(exclude_none=True, exclude={"steps"})))
    return habits.habit_json(session, habit, crew_life.local_today(session))


@router.put("/api/v2/habits/{habit_id}/days/{day}")
def set_habit_day(habit_id: int, day: date, body: Day, session: Session = Depends(session_dep)):
    habit = habits.set_habit_day(session, _get(session, Habit, habit_id), day, body.done)
    return habits.habit_json(session, habit, crew_life.local_today(session))


@router.post("/api/v2/routines", status_code=201)
def add_routine(body: NewRoutine, session: Session = Depends(session_dep)):
    routine = _run(lambda: habits.add_routine(session, body.title, [step.model_dump() for step in body.steps], body.cadence,
                                              body.time_segment, body.room, body.client_id))
    if body.child is not None:
        routine = _run(lambda: quarters.tag_routine(session, routine, body.child))
    return habits.routine_json(session, routine, crew_life.local_today(session))


@router.patch("/api/v2/routines/{routine_id}")
def edit_routine(routine_id: int, body: Change, session: Session = Depends(session_dep)):
    routine = _get(session, Routine, routine_id)
    changes = body.model_dump(exclude_none=True)
    _run(lambda: habits.edit_routine(session, routine, changes))
    return habits.routine_json(session, routine, crew_life.local_today(session))


@router.put("/api/v2/routines/{routine_id}/days/{day}")
def set_routine_day(routine_id: int, day: date, body: Day, session: Session = Depends(session_dep)):
    routine = habits.set_routine_day(session, _get(session, Routine, routine_id), day, body.done, body.minutes)
    return habits.routine_json(session, routine, crew_life.local_today(session))


@router.get("/api/v2/search")
def find(q: str = "", session: Session = Depends(session_dep)):
    return search.run(session, q)
