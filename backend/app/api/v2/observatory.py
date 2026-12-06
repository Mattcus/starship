"""The Observatory for the iPhone app (Phase 4, slice A). Every write is safe to repeat from the offline queue."""
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session

from ... import captains_log, observatory, week_load
from ...models import LogEntry, Win
from ..common import session_dep
from .auth import require_device

router = APIRouter(dependencies=[Depends(require_device)])


class CalmStart(BaseModel):
    kind: str = "hour"
    client_id: str = Field(default="", max_length=120)


class NewCheckIn(BaseModel):
    mood: int
    energy: int
    note: str = Field(default="", max_length=500)
    at: datetime | None = None  # when he tapped it, if it was queued offline
    client_id: str = Field(default="", max_length=120)


@router.get("/api/v2/observatory")
def get_observatory(session: Session = Depends(session_dep)) -> dict:
    return observatory.screen(session)


@router.post("/api/v2/observatory/calm")
def start_calm(body: CalmStart, session: Session = Depends(session_dep)) -> dict:
    try:
        observatory.start_calm(session, body.kind, body.client_id)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return observatory.screen(session)


@router.delete("/api/v2/observatory/calm")
def end_calm(session: Session = Depends(session_dep)) -> dict:
    observatory.end_calm(session)
    return observatory.screen(session)


@router.post("/api/v2/observatory/checkins")
def add_checkin(body: NewCheckIn, session: Session = Depends(session_dep)) -> dict:
    try:
        observatory.add_checkin(session, body.mood, body.energy, body.note, body.client_id, body.at)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return observatory.screen(session)


# ---------------------------------------------------------------- slice B: log, wins, week, rest, wind-down

class NewEntry(BaseModel):
    text: str = Field(max_length=4000)
    day: date | None = None
    client_id: str = Field(default="", max_length=120)


class EntryChange(BaseModel):
    text: str | None = Field(default=None, max_length=4000)
    archived: bool | None = None


class NewWin(BaseModel):
    title: str = Field(max_length=200)
    day: date | None = None
    client_id: str = Field(default="", max_length=120)


class MoveMission(BaseModel):
    task_id: int
    to: date


class RestPlan(BaseModel):
    day: date
    kind: str = "evening"


class WindDown(BaseModel):
    time: str | None = Field(default=None, max_length=5)  # "21:30", or "" to turn it off
    create_routine: bool = False


def _fail(error: Exception) -> HTTPException:
    return HTTPException(404 if isinstance(error, LookupError) else 422, str(error))


@router.post("/api/v2/observatory/log")
def add_entry(body: NewEntry, session: Session = Depends(session_dep)) -> dict:
    try:
        captains_log.add_entry(session, body.text, body.day, body.client_id)
    except ValueError as error:
        raise _fail(error) from error
    return observatory.screen(session)


@router.patch("/api/v2/observatory/log/{entry_id}")
def edit_entry(entry_id: int, body: EntryChange, session: Session = Depends(session_dep)) -> dict:
    row = session.get(LogEntry, entry_id)
    if row is None:
        raise HTTPException(404, "That entry isn't there any more.")
    try:
        captains_log.edit_entry(session, row, body.text, body.archived)
    except ValueError as error:
        raise _fail(error) from error
    return observatory.screen(session)


@router.post("/api/v2/observatory/log/prompt/hide")
def hide_prompt(session: Session = Depends(session_dep)) -> dict:
    captains_log.hide_prompt(session)
    return observatory.screen(session)


@router.post("/api/v2/observatory/wins")
def add_win(body: NewWin, session: Session = Depends(session_dep)) -> dict:
    try:
        captains_log.add_win(session, body.title, body.day, body.client_id)
    except ValueError as error:
        raise _fail(error) from error
    return observatory.screen(session)


@router.delete("/api/v2/observatory/wins/{win_id}")
def remove_win(win_id: int, session: Session = Depends(session_dep)) -> dict:
    row = session.get(Win, win_id)
    if row is not None:
        captains_log.remove_win(session, row)
    return observatory.screen(session)


@router.post("/api/v2/observatory/load/move")
def move_mission(body: MoveMission, session: Session = Depends(session_dep)) -> dict:
    try:
        week_load.move_mission(session, body.task_id, body.to)
    except (LookupError, ValueError) as error:
        raise _fail(error) from error
    return observatory.screen(session)


@router.post("/api/v2/observatory/rest")
def plan_rest(body: RestPlan, session: Session = Depends(session_dep)) -> dict:
    try:
        week_load.plan_rest(session, body.day, body.kind)
    except ValueError as error:
        raise _fail(error) from error
    return observatory.screen(session)


@router.put("/api/v2/observatory/winddown")
def set_winddown(body: WindDown, session: Session = Depends(session_dep)) -> dict:
    try:
        week_load.set_winddown(session, body.time, body.create_routine)
    except ValueError as error:
        raise _fail(error) from error
    return observatory.screen(session)
