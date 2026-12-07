"""The Rec Room for the iPhone app (Phase 5, slice G). Every write is Marcus's own tap and safe to repeat from the
offline queue. The screen reads the cache; only "Check now" talks to TMDB or RAWG, and only with titles and ids."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session

from ... import rec
from ...models import ReleaseWatch
from ..common import session_dep
from .auth import require_device

router = APIRouter(dependencies=[Depends(require_device)])


class RecItemIn(BaseModel):
    id: int | None = None
    client_id: str = Field(default="", max_length=120)
    kind: str = Field(default="show", max_length=20)
    title: str = Field(default="", max_length=200)
    status: str = Field(default="want", max_length=20)
    minutes: int | None = None
    episodes: int | None = None
    season: int | None = None
    episode: int | None = None
    percent: int | None = None
    chapter: str = Field(default="", max_length=80)
    effort: str = Field(default="easy", max_length=10)
    rating: int | None = None
    genres: list[str] = Field(default_factory=list, max_length=8)
    year: int | None = None
    notes: str = Field(default="", max_length=1000)


class FinishIn(BaseModel):
    rating: int | None = None


def _item(session: Session, key: str):
    row = rec.find(session, key)
    if row is None or row.archived:
        raise HTTPException(404, "Not found")
    return row


def _release(session: Session, key: int) -> ReleaseWatch:
    row = session.get(ReleaseWatch, key)
    if row is None:
        raise HTTPException(404, "Not found")
    return row


@router.get("/api/v2/rec")
def rec_screen(session: Session = Depends(session_dep)) -> dict:
    rec.seed(session)
    return rec.screen(session)


@router.put("/api/v2/rec/items")
def save_item(body: RecItemIn, session: Session = Depends(session_dep)) -> dict:
    try:
        return rec.item_json(rec.save_item(session, body.model_dump()))
    except ValueError as error:
        raise HTTPException(422, str(error))


@router.post("/api/v2/rec/items/{key}/next")
def next_up(key: str, session: Session = Depends(session_dep)) -> dict:
    """'Watched it': on to the next episode. Not safe to repeat by design, so the phone sends it once per tap."""
    try:
        return rec.item_json(rec.next_up(session, _item(session, key)))
    except ValueError as error:
        raise HTTPException(422, str(error))


@router.post("/api/v2/rec/items/{key}/finish")
def finish(key: str, body: FinishIn | None = None, session: Session = Depends(session_dep)) -> dict:
    return rec.item_json(rec.finish(session, _item(session, key), body.rating if body else None))


@router.delete("/api/v2/rec/items/{key}")
def remove_item(key: str, session: Session = Depends(session_dep)) -> dict:
    row = rec.find(session, key)
    if row is not None:
        row.archived, row.updated_at = True, rec._now()
        session.add(row)
        session.commit()
    return {"ok": True}


@router.post("/api/v2/rec/releases/check")
def check_releases(session: Session = Depends(session_dep)) -> dict:
    """Marcus's own 'Check now' (the daily job does the rest)."""
    result = rec.check(session, force=True)
    return {**result, "screen": rec.screen(session)}


@router.post("/api/v2/rec/releases/{key}/add")
def add_release(key: int, session: Session = Depends(session_dep)) -> dict:
    return rec.item_json(rec.add_release(session, _release(session, key)))


@router.post("/api/v2/rec/releases/{key}/not-for-me")
def not_for_me(key: int, session: Session = Depends(session_dep)) -> dict:
    rec.not_for_me(session, _release(session, key))
    return {"ok": True}
