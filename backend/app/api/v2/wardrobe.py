"""The Wardrobe for the iPhone app (Phase 3). Every write is safe to repeat from the offline queue.
A new photo starts the Stylist's tagging in the background; the response never waits for it."""
from datetime import date as date_type

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlmodel import Session

from ... import outfits, wardrobe, wardrobe_gaps, wardrobe_tagging, weather
from ...models import WardrobeItem
from ..common import session_dep
from .auth import require_device

router = APIRouter(dependencies=[Depends(require_device)])

PHOTO_FIELD = Field(default="", max_length=6_000_000)  # base64 of a photo the phone has already shrunk


class NewItem(BaseModel):
    name: str = Field(default="", max_length=120)
    layer: str = ""
    category: str = ""
    colours: list[str] = Field(default_factory=list, max_length=6)
    warmth: int | None = None
    formality: int | None = None
    rain_ok: bool = False
    seasons: list[str] = Field(default_factory=list, max_length=4)
    comfort: int | None = None
    favourite: bool = False
    notes: str = Field(default="", max_length=2000)
    look: dict | None = None  # how it's drawn on his figure; only what differs from its kind
    photo: str = PHOTO_FIELD
    client_id: str = Field(default="", max_length=120)


class ItemChange(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    layer: str | None = None
    category: str | None = None
    colours: list[str] | None = Field(default=None, max_length=6)
    warmth: int | None = None
    formality: int | None = None
    rain_ok: bool | None = None
    seasons: list[str] | None = Field(default=None, max_length=4)
    comfort: int | None = None
    favourite: bool | None = None
    status: str | None = None
    notes: str | None = Field(default=None, max_length=2000)
    look: dict | None = None  # replaces the piece's own look choices
    accept: bool | None = None  # Marcus accepts the Stylist's suggested tags as they are


class RuleChange(BaseModel):
    value: bool | int | str


class DressLevel(BaseModel):
    title: str = Field(default="", max_length=200)
    calendar_name: str = Field(default="", max_length=200)
    level: str = ""  # casual, smart_casual, smart, formal, or "" to clear


class NewPhoto(BaseModel):
    photo: str = Field(min_length=1, max_length=6_000_000)


def _item(session: Session, item_id: int) -> WardrobeItem:
    row = session.get(WardrobeItem, item_id)
    if row is None:
        raise HTTPException(404, "That piece isn't in the Wardrobe.")
    return row


@router.get("/api/v2/wardrobe")
def get_wardrobe(background: BackgroundTasks, session: Session = Depends(session_dep)):
    if weather.needs_refresh(session):
        background.add_task(weather.refresh_job)
    return wardrobe.screen(session)


@router.post("/api/v2/wardrobe/items", status_code=201)
def add_item(body: NewItem, background: BackgroundTasks, session: Session = Depends(session_dep)):
    try:
        item = wardrobe.add_item(session, **body.model_dump())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if item.tag_state == "needs_tags" and item.photo:
        background.add_task(wardrobe_tagging.tagging_job)
    return wardrobe.screen(session)


@router.patch("/api/v2/wardrobe/items/{item_id}")
def edit_item(item_id: int, body: ItemChange, session: Session = Depends(session_dep)):
    try:
        wardrobe.edit_item(session, _item(session, item_id), body.model_dump(exclude_unset=True))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return wardrobe.screen(session)


@router.put("/api/v2/wardrobe/items/{item_id}/photo")
def replace_photo(item_id: int, body: NewPhoto, background: BackgroundTasks, session: Session = Depends(session_dep)):
    try:
        item = wardrobe.replace_photo(session, _item(session, item_id), body.photo)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if item.tag_state == "needs_tags":
        background.add_task(wardrobe_tagging.tagging_job)
    return wardrobe.screen(session)


@router.get("/api/v2/wardrobe/photos/{name}")
def get_photo(name: str):
    path = wardrobe.photo_path(name)
    if path is None:
        raise HTTPException(404, "Photo not found")
    # Stored photos never change (a new photo gets a new name), so the phone can keep them for good.
    return FileResponse(path, headers={"Cache-Control": "private, max-age=31536000, immutable"})


@router.get("/api/v2/wardrobe/style")
def get_style(session: Session = Depends(session_dep)):
    """How Sasha picks outfits (the style rules) and the dress level of upcoming events and calendars."""
    return {"rules": outfits.rules_json(session), "dress": outfits.dress_screen(session)}


@router.put("/api/v2/wardrobe/style/rules/{key}")
def set_style_rule(key: str, body: RuleChange, session: Session = Depends(session_dep)):
    """Marcus changes a rule himself (no approval needed: he's the captain)."""
    try:
        outfits.set_rule(session, key, body.value, set_by="marcus")
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return get_style(session)


@router.put("/api/v2/wardrobe/style/dress")
def set_dress_level(body: DressLevel, session: Session = Depends(session_dep)):
    try:
        outfits.set_dress_level(session, title=body.title, calendar_name=body.calendar_name, level=body.level)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return get_style(session)


# ---------------------------------------------------------------- slice E: trying on, wearing it, saved outfits

class OutfitCheck(BaseModel):
    item_ids: list[int] = Field(default_factory=list, max_length=12)
    date: date_type | None = None


class Wearing(BaseModel):
    item_ids: list[int] = Field(min_length=1, max_length=12)
    date: date_type | None = None
    source: str = "pick"
    outfit_id: int | None = None
    client_id: str = Field(default="", max_length=80)


class SaveOutfit(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    item_ids: list[int] = Field(min_length=1, max_length=12)
    client_id: str = Field(default="", max_length=80)


class OutfitChange(BaseModel):
    name: str | None = Field(default=None, max_length=80)
    archived: bool | None = None


@router.post("/api/v2/wardrobe/outfit/check")
def check_outfit(body: OutfitCheck, session: Session = Depends(session_dep)):
    """The customiser: the reason and warnings for pieces Marcus put together."""
    return outfits.check(session, body.item_ids, body.date)


@router.post("/api/v2/wardrobe/wear")
def wearing_this(body: Wearing, session: Session = Depends(session_dep)):
    """"Wearing this": logs the outfit for the recent-wears rule. Safe to resend."""
    try:
        outfits.wear(session, item_ids=body.item_ids, day=body.date, source=body.source, outfit_id=body.outfit_id, client_id=body.client_id)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return wardrobe.screen(session)


@router.post("/api/v2/wardrobe/outfits")
def save_outfit(body: SaveOutfit, session: Session = Depends(session_dep)):
    try:
        outfits.save(session, name=body.name, item_ids=body.item_ids, client_id=body.client_id)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return wardrobe.screen(session)


@router.patch("/api/v2/wardrobe/outfits/{outfit_id}")
def change_outfit(outfit_id: int, body: OutfitChange, session: Session = Depends(session_dep)):
    try:
        outfits.edit_saved(session, outfit_id, name=body.name, archived=body.archived)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    return wardrobe.screen(session)


# ---------------------------------------------------------------- slice F: the wishlist and gaps

class NewWish(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    link: str = Field(default="", max_length=500)
    note: str = Field(default="", max_length=500)
    gap_key: str = Field(default="", max_length=40)
    client_id: str = Field(default="", max_length=80)


class WishChange(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    link: str | None = Field(default=None, max_length=500)
    note: str | None = Field(default=None, max_length=500)
    status: str | None = None


@router.post("/api/v2/wardrobe/wishlist")
def add_wish(body: NewWish, session: Session = Depends(session_dep)):
    try:
        wardrobe_gaps.add(session, name=body.name, link=body.link, note=body.note, gap_key=body.gap_key, client_id=body.client_id)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return wardrobe.screen(session)


@router.patch("/api/v2/wardrobe/wishlist/{wish_id}")
def change_wish(wish_id: int, body: WishChange, session: Session = Depends(session_dep)):
    try:
        wardrobe_gaps.edit(session, wish_id, name=body.name, link=body.link, note=body.note, status=body.status)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return wardrobe.screen(session)


@router.post("/api/v2/wardrobe/gaps/{key}/hide")
def hide_gap(key: str, session: Session = Depends(session_dep)):
    """"Not now": quiet for six months."""
    wardrobe_gaps.hide(session, key[:40])
    return wardrobe.screen(session)
