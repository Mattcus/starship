"""The Quarters for the iPhone app (Phase 5). Every write is Marcus's own tap and safe to repeat from the offline queue."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from ... import quarters
from ...models import ActivityIdea, AdminItem, Gathering, HomeJob, HomeProject, KeyDate, Milestone, Person, ShoppingItem, Trip, TripItem, Warranty, WishItem
from ..common import session_dep
from .auth import require_device

router = APIRouter(dependencies=[Depends(require_device)])


class AdminIn(BaseModel):
    id: int | None = None
    client_id: str = Field(default="", max_length=120)
    kind: str = Field(default="renewal", max_length=20)
    title: str = Field(default="", max_length=160)
    person: str = Field(default="", max_length=60)
    due: str | None = None
    due_time: str = Field(default="", max_length=5)
    warn_days: int | None = None
    repeat_months: int = 0
    place: str = Field(default="", max_length=160)
    kept_at: str = Field(default="", max_length=160)
    cost_cents: int | None = None
    notes: str = Field(default="", max_length=1000)


def _row(session: Session, key: str) -> AdminItem:
    row = session.get(AdminItem, int(key)) if key.isdigit() else None
    row = row or session.exec(select(AdminItem).where(AdminItem.client_id == key)).first()
    if row is None:
        raise HTTPException(404, "Not found")
    return row


@router.get("/api/v2/quarters")
def get_quarters(session: Session = Depends(session_dep)) -> dict:
    return quarters.screen(session)


@router.put("/api/v2/quarters/admin")
def save_admin(body: AdminIn, session: Session = Depends(session_dep)) -> dict:
    data = body.model_dump()
    if data["warn_days"] is None:
        data.pop("warn_days")
    try:
        row = quarters.save_item(session, data)
    except ValueError as error:
        raise HTTPException(422, str(error))
    return quarters.item_json(row, quarters._today(session))


@router.post("/api/v2/quarters/admin/{key}/done")
def admin_done(key: str, session: Session = Depends(session_dep)) -> dict:
    row = quarters.mark_done(session, _row(session, key))
    return quarters.item_json(row, quarters._today(session))


@router.delete("/api/v2/quarters/admin/{key}")
def remove_admin(key: str, session: Session = Depends(session_dep)) -> dict:
    try:
        quarters.remove_item(session, _row(session, key))
    except HTTPException:
        pass  # already gone: a repeat from the offline queue
    return {"ok": True}


# ---------------------------------------------------------------- slice B: the home

class JobIn(BaseModel):
    id: int | None = None
    client_id: str = Field(default="", max_length=120)
    title: str = Field(default="", max_length=160)
    every_days: int = 7
    next_due: str | None = None
    warn_days: int = 0
    evening_before: bool = False
    notes: str = Field(default="", max_length=1000)


class StepIn(BaseModel):
    text: str = Field(default="", max_length=160)
    done: bool = False


class ProjectIn(BaseModel):
    id: int | None = None
    client_id: str = Field(default="", max_length=120)
    title: str = Field(default="", max_length=160)
    steps: list[StepIn] = []
    budget_cents: int | None = None
    notes: str = Field(default="", max_length=1000)
    status: str = "open"


class WishIn(BaseModel):
    id: int | None = None
    client_id: str = Field(default="", max_length=120)
    title: str = Field(default="", max_length=160)
    for_person: str = Field(default="home", max_length=60)
    price_cents: int | None = None
    link: str = Field(default="", max_length=500)
    notes: str = Field(default="", max_length=1000)
    status: str = "wanted"


class WarrantyIn(BaseModel):
    id: int | None = None
    client_id: str = Field(default="", max_length=120)
    item: str = Field(default="", max_length=160)
    bought_at: str = Field(default="", max_length=160)
    bought_on: str | None = None
    ends_on: str | None = None
    link: str = Field(default="", max_length=500)
    notes: str = Field(default="", max_length=1000)


class ShoppingIn(BaseModel):
    client_id: str = Field(default="", max_length=120)
    name: str = Field(default="", max_length=200)
    amount: str = Field(default="", max_length=60)


class ShoppingChange(BaseModel):
    ticked: bool | None = None
    archived: bool | None = None


def _find(session: Session, model, key: str):
    row = session.get(model, int(key)) if key.isdigit() else None
    return row or session.exec(select(model).where(model.client_id == key)).first()


def _save(saver, session: Session, body: BaseModel):
    try:
        return saver(session, body.model_dump())
    except ValueError as error:
        raise HTTPException(422, str(error))


@router.put("/api/v2/quarters/jobs")
def save_job(body: JobIn, session: Session = Depends(session_dep)) -> dict:
    return quarters.job_json(_save(quarters.save_job, session, body), quarters._today(session))


@router.post("/api/v2/quarters/jobs/{key}/done")
def job_done(key: str, session: Session = Depends(session_dep)) -> dict:
    row = _find(session, HomeJob, key)
    if row is None:
        raise HTTPException(404, "Not found")
    return quarters.job_json(quarters.job_done(session, row), quarters._today(session))


@router.put("/api/v2/quarters/projects")
def save_project(body: ProjectIn, session: Session = Depends(session_dep)) -> dict:
    return quarters.project_json(_save(quarters.save_project, session, body))


@router.put("/api/v2/quarters/wishes")
def save_wish(body: WishIn, session: Session = Depends(session_dep)) -> dict:
    return quarters.wish_json(session, _save(quarters.save_wish, session, body))


@router.post("/api/v2/quarters/wishes/{key}/goal")
def save_for(key: str, session: Session = Depends(session_dep)) -> dict:
    row = _find(session, WishItem, key)
    if row is None:
        raise HTTPException(404, "Not found")
    try:
        quarters.save_for(session, row)
    except ValueError as error:
        raise HTTPException(422, str(error))
    return quarters.wish_json(session, row)


@router.put("/api/v2/quarters/warranties")
def save_warranty(body: WarrantyIn, session: Session = Depends(session_dep)) -> dict:
    return quarters.warranty_json(_save(quarters.save_warranty, session, body), quarters._today(session))


@router.delete("/api/v2/quarters/{kind}/{key}")
def remove_home(kind: str, key: str, session: Session = Depends(session_dep)) -> dict:
    """Hide a job, project, wish, warranty, person, date or get-together. Safe to repeat."""
    model = {"jobs": HomeJob, "projects": HomeProject, "wishes": WishItem, "warranties": Warranty,
             "people": Person, "dates": KeyDate, "gatherings": Gathering, "ideas": ActivityIdea,
             "milestones": Milestone, "trips": Trip, "tripitems": TripItem}.get(kind)
    if model is None:
        raise HTTPException(404, "Not found")
    row = _find(session, model, key)
    if row is not None and model is Person:
        quarters.remove_person(session, row)
    elif row is not None and model is Trip:
        quarters.remove_trip(session, row)
    elif row is not None and model is TripItem:
        quarters.remove_trip_item(session, row)
    elif row is not None:
        if model is WishItem:
            row.status = "removed"
        else:
            row.archived = True
        row.updated_at = quarters._now()
        session.add(row)
        session.commit()
    return {"ok": True}


@router.post("/api/v2/quarters/shopping")
def add_shopping(body: ShoppingIn, session: Session = Depends(session_dep)) -> dict:
    try:
        row = quarters.add_shopping(session, body.name, body.amount, body.client_id)
    except ValueError as error:
        raise HTTPException(422, str(error))
    return {"id": row.id, "client_id": row.client_id, "name": row.name, "amount": row.amount, "ticked": row.ticked}


@router.patch("/api/v2/quarters/shopping/{key}")
def change_shopping(key: str, body: ShoppingChange, session: Session = Depends(session_dep)) -> dict:
    row = _find(session, ShoppingItem, key)
    if row is None:
        raise HTTPException(404, "That line isn't on the list.")
    quarters.change_shopping(session, row, body.model_dump(exclude_unset=True))
    return {"ok": True}


@router.post("/api/v2/quarters/shopping/clear-ticked")
def clear_ticked(session: Session = Depends(session_dep)) -> dict:
    return {"cleared": quarters.clear_ticked_shopping(session)}


# ---------------------------------------------------------------- slice C: family and friends

class BirthdayIn(BaseModel):
    month: int
    day: int
    year: int | None = None


class GiftIn(BaseModel):
    id: int | None = None
    client_id: str = Field(default="", max_length=120)
    text: str = Field(default="", max_length=200)
    price_cents: int | None = None
    link: str = Field(default="", max_length=500)
    status: str = "idea"


class PersonIn(BaseModel):
    id: int | None = None
    client_id: str = Field(default="", max_length=120)
    name: str = Field(default="", max_length=80)
    circle: str = "family"
    relationship: str = Field(default="", max_length=60)
    catchup_days: int = 0
    datenight_days: int | None = None  # his wife only
    break_days: int | None = None  # his wife only
    school: str | None = Field(default=None, max_length=120)  # a child only
    school_info: str | None = Field(default=None, max_length=1000)  # a child only
    notes: str = Field(default="", max_length=1000)
    birthday: BirthdayIn | None = None
    gifts: list[GiftIn] = []


class KeyDateIn(BaseModel):
    id: int | None = None
    client_id: str = Field(default="", max_length=120)
    kind: str = "anniversary"
    title: str = Field(default="", max_length=160)
    person: str | int | None = None  # a person's id or client_id
    month: int
    day: int
    year: int | None = None
    warn_days: int = 14
    notes: str = Field(default="", max_length=1000)


class GuestIn(BaseModel):
    name: str = Field(default="", max_length=80)
    bringing: str = Field(default="", max_length=120)


class GatheringIn(BaseModel):
    id: int | None = None
    client_id: str = Field(default="", max_length=120)
    title: str = Field(default="", max_length=160)
    on: str | None = None
    at_time: str = Field(default="", max_length=5)
    place: str = Field(default="", max_length=160)
    people: list[str | int] = []  # ids or client_ids
    guests: list[GuestIn] = []
    notes: str = Field(default="", max_length=1000)
    status: str = "planned"


def _found(session: Session, model, key: str):
    row = _find(session, model, key)
    if row is None or getattr(row, "archived", False):
        raise HTTPException(404, "Not found")
    return row


@router.put("/api/v2/quarters/people")
def save_person(body: PersonIn, session: Session = Depends(session_dep)) -> dict:
    row = _save(quarters.save_person, session, body)
    return quarters.person_json(session, row, quarters._today(session))


@router.post("/api/v2/quarters/people/{key}/in-touch")
def person_in_touch(key: str, session: Session = Depends(session_dep)) -> dict:
    row = quarters.in_touch(session, _found(session, Person, key))
    return quarters.person_json(session, row, quarters._today(session))


@router.put("/api/v2/quarters/dates")
def save_date(body: KeyDateIn, session: Session = Depends(session_dep)) -> dict:
    row = _save(quarters.save_key_date, session, body)
    return quarters.key_date_json(session, row, quarters._today(session))


@router.post("/api/v2/quarters/dates/{key}/done")
def date_done(key: str, session: Session = Depends(session_dep)) -> dict:
    row = quarters.key_date_done(session, _found(session, KeyDate, key))
    return quarters.key_date_json(session, row, quarters._today(session))


@router.put("/api/v2/quarters/gatherings")
def save_gathering(body: GatheringIn, session: Session = Depends(session_dep)) -> dict:
    row = _save(quarters.save_gathering, session, body)
    return quarters.gathering_json(session, row, quarters._today(session))


@router.post("/api/v2/quarters/gatherings/{key}/done")
def gathering_done(key: str, session: Session = Depends(session_dep)) -> dict:
    row = quarters.gathering_done(session, _found(session, Gathering, key))
    return quarters.gathering_json(session, row, quarters._today(session))


# ---------------------------------------------------------------- slice D: his wife

class IdeaIn(BaseModel):
    id: int | None = None
    client_id: str = Field(default="", max_length=120)
    for_whom: str = "date"
    text: str = Field(default="", max_length=160)
    setting: str = "either"
    cost: int = 1
    notes: str = Field(default="", max_length=1000)


class DateNightIn(BaseModel):
    day: str | None = None  # an evening; the best free one if left out
    idea: str | int | None = None  # an idea's id or client_id
    done: bool = False  # "we had one tonight"


class BreakDayIn(BaseModel):
    day: str | None = None


@router.put("/api/v2/quarters/ideas")
def save_idea(body: IdeaIn, session: Session = Depends(session_dep)) -> dict:
    return quarters.idea_json(_save(quarters.save_idea, session, body))


@router.post("/api/v2/quarters/partner/date-night")
def date_night(body: DateNightIn, session: Session = Depends(session_dep)) -> dict:
    try:
        if body.done:
            row = quarters.log_date_night(session)
        else:
            row = quarters.book_date_night(session, quarters._date(body.day), str(body.idea) if body.idea is not None else None)
    except ValueError as error:
        raise HTTPException(422, str(error))
    return quarters.gathering_json(session, row, quarters._today(session))


@router.post("/api/v2/quarters/partner/break-day")
def break_day(body: BreakDayIn, session: Session = Depends(session_dep)) -> dict:
    try:
        block = quarters.plan_break_day(session, quarters._date(body.day))
    except ValueError as error:
        raise HTTPException(422, str(error))
    return {"id": block.id, "title": block.title, "start_at": block.start_at.isoformat(), "status": block.status}


# ---------------------------------------------------------------- slice E: kids

class MilestoneIn(BaseModel):
    id: int | None = None
    client_id: str = Field(default="", max_length=120)
    person: str | int | None = None  # the child's id or client_id
    title: str = Field(default="", max_length=160)
    on: str | None = None
    notes: str = Field(default="", max_length=1000)


@router.put("/api/v2/quarters/milestones")
def save_milestone(body: MilestoneIn, session: Session = Depends(session_dep)) -> dict:
    data = body.model_dump(exclude_none=True)
    if "person" in data:
        data["person"] = str(data["person"])
    try:
        row = quarters.save_milestone(session, data)
    except ValueError as error:
        raise HTTPException(422, str(error))
    return quarters.milestone_json(row, quarters._today(session))


@router.post("/api/v2/quarters/ideas/{key}/used")
def idea_used(key: str, session: Session = Depends(session_dep)) -> dict:
    """'We did it' on an activity idea: it goes to the back of the queue. Safe to repeat."""
    row = _find(session, ActivityIdea, key)
    if row is None:
        raise HTTPException(404, "Not found")
    return quarters.idea_json(quarters.idea_used(session, row))


# ---------------------------------------------------------------- slice F: trips

class TripIn(BaseModel):
    id: int | None = None
    client_id: str = Field(default="", max_length=120)
    title: str = Field(default="", max_length=160)
    place: str = Field(default="", max_length=160)
    starts: str | None = None
    ends: str | None = None
    budget_cents: int | None = Field(default=None, ge=0)
    climate: str = Field(default="", max_length=10)
    wet: bool = False
    near_home: bool = False
    notes: str = Field(default="", max_length=2000)
    status: str = Field(default="planning", max_length=20)


class TripItemIn(BaseModel):
    id: int | None = None
    client_id: str = Field(default="", max_length=120)
    trip: str | int | None = None  # the trip's id or client_id; none for the usual packing list
    kind: str = Field(default="packing", max_length=20)
    title: str = Field(default="", max_length=160)
    done: bool = False
    on: str | None = None
    at_time: str = Field(default="", max_length=5)
    end_time: str = Field(default="", max_length=5)
    place: str = Field(default="", max_length=160)
    cost_cents: int | None = Field(default=None, ge=0)
    ref: str = Field(default="", max_length=120)
    notes: str = Field(default="", max_length=1000)


class PackOutfitIn(BaseModel):
    item_ids: list[int] = Field(default_factory=list, max_length=20)


class TickIn(BaseModel):
    done: bool | None = None


def _trip_or_404(session: Session, key: str) -> Trip:
    row = _find(session, Trip, key)
    if row is None or row.archived:
        raise HTTPException(404, "Not found")
    return row


def _trip_out(session: Session, row: Trip) -> dict:
    return quarters.trip_json(session, row, quarters._today(session))


@router.put("/api/v2/quarters/trips")
def save_trip(body: TripIn, session: Session = Depends(session_dep)) -> dict:
    return _trip_out(session, _save(quarters.save_trip, session, body))


@router.put("/api/v2/quarters/tripitems")
def save_trip_item(body: TripItemIn, session: Session = Depends(session_dep)) -> dict:
    data = body.model_dump()
    if data.get("trip") is not None:
        data["trip"] = str(data["trip"])
    try:
        row = quarters.save_trip_item(session, data)
    except ValueError as error:
        raise HTTPException(422, str(error))
    return quarters.trip_item_json(session, row)


@router.post("/api/v2/quarters/tripitems/{key}/tick")
def tick_trip_item(key: str, body: TickIn | None = None, session: Session = Depends(session_dep)) -> dict:
    """Tick a booking or something packed (or untick it). Sending `done` makes it safe to repeat."""
    row = _find(session, TripItem, key)
    if row is None or row.archived:
        raise HTTPException(404, "Not found")
    return quarters.trip_item_json(session, quarters.tick_trip_item(session, row, body.done if body else None))


@router.post("/api/v2/quarters/trips/{key}/goal")
def trip_goal(key: str, session: Session = Depends(session_dep)) -> dict:
    row = _trip_or_404(session, key)
    try:
        quarters.trip_goal(session, row)
    except ValueError as error:
        raise HTTPException(422, str(error))
    return _trip_out(session, row)


@router.post("/api/v2/quarters/trips/{key}/pack-usual")
def pack_usual(key: str, session: Session = Depends(session_dep)) -> dict:
    row = _trip_or_404(session, key)
    quarters.pack_usual(session, row)
    return _trip_out(session, row)


@router.post("/api/v2/quarters/trips/{key}/save-usual")
def save_usual(key: str, session: Session = Depends(session_dep)) -> dict:
    row = _trip_or_404(session, key)
    try:
        return {"usual": quarters.save_usual(session, row)}
    except ValueError as error:
        raise HTTPException(422, str(error))


@router.post("/api/v2/quarters/trips/{key}/pack-outfit")
def pack_outfit(key: str, body: PackOutfitIn, session: Session = Depends(session_dep)) -> dict:
    row = _trip_or_404(session, key)
    quarters.pack_outfit(session, row, body.item_ids)
    return _trip_out(session, row)
