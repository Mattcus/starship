"""Today's Melbourne weather for any screen (Phase 3, slice C). Answers from the cache straight away; if the
forecast is over an hour old it's refreshed in the background, at most once an hour."""
from fastapi import APIRouter, BackgroundTasks, Depends
from sqlmodel import Session

from ... import weather
from ..common import session_dep
from .auth import require_device

router = APIRouter(dependencies=[Depends(require_device)])


@router.get("/api/v2/weather")
def get_weather(background: BackgroundTasks, session: Session = Depends(session_dep)):
    if weather.needs_refresh(session):
        background.add_task(weather.refresh_job)
    return weather.forecast(session)
