"""The Gym for the iPhone app (Phase 4, slice F). Every write is safe to repeat from the offline queue.
A workout is logged on the phone and sent once it's finished; picking a starter plan is Marcus's own tap.
Plans the Coach writes arrive as approval cards in chat, not here."""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session

from ... import build, gym
from ...models import BodyMeasure, Workout
from ..common import session_dep
from .auth import require_device

router = APIRouter(dependencies=[Depends(require_device)])


class StarterIn(BaseModel):
    place: str = Field(default="gym", max_length=60)  # a place key (older apps send gym or home)
    days: int = 3


class PlanExerciseIn(BaseModel):
    name: str = Field(max_length=60)
    sets: int = 3
    reps: int = 8
    weight_kg: float = 0
    step_kg: float = 0
    rest_s: int = 90


class PlanDayIn(BaseModel):
    key: str = Field(default="", max_length=8)
    name: str = Field(default="", max_length=40)
    kind: str = "strength"
    minutes: int = 45
    outdoor: bool = False
    distance_km: float = 0
    place: str = Field(default="", max_length=60)
    exercises: list[PlanExerciseIn] = []


class PlanIn(BaseModel):
    name: str = Field(default="", max_length=120)
    goal: str = Field(default="", max_length=300)
    days_per_week: int = 3
    place: str = Field(default="gym", max_length=60)
    injuries: str = Field(default="", max_length=500)
    days: list[PlanDayIn] = []


class PlaceIn(BaseModel):
    key: str = Field(max_length=60)
    name: str | None = Field(default=None, max_length=60)
    kind: str | None = None
    equipment: list[str] | None = None


class TodayPlaceIn(BaseModel):
    place: str | None = Field(default=None, max_length=60)


class SetIn(BaseModel):
    exercise: str = Field(max_length=120)
    set_no: int = 1
    target_reps: int = 0
    reps: int = 0
    weight_kg: float = 0
    done: bool = False


class WorkoutIn(BaseModel):
    client_id: str = Field(default="", max_length=120)
    day: str | None = None
    plan_id: int | None = None
    day_key: str = Field(default="", max_length=8)
    name: str = Field(default="", max_length=120)
    kind: str = "strength"
    shortened: bool = False
    started_at: datetime | None = None
    finished_at: datetime | None = None
    minutes: int | None = None
    note: str = Field(default="", max_length=500)
    sets: list[SetIn] = []


class SkipIn(BaseModel):
    client_id: str = Field(default="", max_length=120)
    day_key: str = Field(default="", max_length=8)
    note: str = Field(default="", max_length=500)


@router.get("/api/v2/gym")
def get_gym(session: Session = Depends(session_dep)) -> dict:
    return gym.screen(session)


@router.post("/api/v2/gym/plan/starter")
def pick_starter(body: StarterIn, session: Session = Depends(session_dep)) -> dict:
    gym.ensure_places(session)
    where = gym.place(session, body.place)
    try:
        if where is None:
            plan = gym.starter(body.place if body.place in gym.PLACES else "gym", body.days)
        else:
            name = "" if where.key in gym.PLACES and where.name.lower() == where.key else where.name
            plan = gym.starter(where.key, body.days, gym.kit(where), where.kind, name)
        gym.set_plan(session, plan, written_by="you")
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return gym.screen(session)


@router.put("/api/v2/gym/plan")
def edit_plan(body: PlanIn, session: Session = Depends(session_dep)) -> dict:
    """Marcus's own edit: the whole plan. Acts straight away; the old version is kept."""
    try:
        gym.edit_plan(session, body.model_dump())
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return gym.screen(session)


@router.put("/api/v2/gym/places")
def save_place(body: PlaceIn, session: Session = Depends(session_dep)) -> dict:
    try:
        gym.save_place(session, body.model_dump())
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return gym.screen(session)


@router.delete("/api/v2/gym/places/{key}")
def remove_place(key: str, session: Session = Depends(session_dep)) -> dict:
    try:
        gym.remove_place(session, key)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return gym.screen(session)


@router.post("/api/v2/gym/today")
def today_place(body: TodayPlaceIn, session: Session = Depends(session_dep)) -> dict:
    """Train somewhere else today only. No place goes back to the plan."""
    gym.set_today_place(session, body.place)
    return gym.screen(session)


@router.post("/api/v2/gym/workouts")
def log_workout(body: WorkoutIn, session: Session = Depends(session_dep)) -> dict:
    data = body.model_dump()
    data["sets"] = [item.model_dump() for item in body.sets]
    try:
        gym.save_workout(session, data)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return gym.screen(session)


@router.post("/api/v2/gym/skip")
def skip_workout(body: SkipIn, session: Session = Depends(session_dep)) -> dict:
    gym.skip(session, body.day_key, body.note, body.client_id)
    return gym.screen(session)


@router.delete("/api/v2/gym/workouts/{workout_id}")
def remove_workout(workout_id: int, session: Session = Depends(session_dep)) -> dict:
    row = session.get(Workout, workout_id)
    if row is not None and not row.archived:
        gym.remove(session, row)
    return gym.screen(session)


# ---------------------------------------------------------------- the build tracker (slice G)

class MeasureIn(BaseModel):
    client_id: str = Field(default="", max_length=120)
    day: str | None = None
    kind: str = Field(max_length=20)
    value: float
    note: str = Field(default="", max_length=200)


class BodyIn(BaseModel):
    height_cm: float | None = None
    body: str | None = None


@router.post("/api/v2/gym/measures")
def add_measure(body: MeasureIn, session: Session = Depends(session_dep)) -> dict:
    try:
        build.add_measure(session, body.model_dump())
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return gym.screen(session)


@router.delete("/api/v2/gym/measures/{measure_id}")
def remove_measure(measure_id: int, session: Session = Depends(session_dep)) -> dict:
    row = session.get(BodyMeasure, measure_id)
    if row is not None and not row.archived:
        build.remove_measure(session, row)
    return gym.screen(session)


@router.post("/api/v2/gym/body")
def set_body(body: BodyIn, session: Session = Depends(session_dep)) -> dict:
    """Height and which formula, shared with the Kitchen's energy budget."""
    from ... import kitchen
    try:
        kitchen.set_profile(session, body.model_dump(exclude_none=True))
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return gym.screen(session)


@router.post("/api/v2/gym/goal")
def add_goal(session: Session = Depends(session_dep)) -> dict:
    """Marcus's own tap: put the weekly workouts goal on the Bridge."""
    build.add_goal(session)
    return gym.screen(session)
