"""The Kitchen for the iPhone app (Phase 4, slices D and E). Every write is safe to repeat from the offline queue.
Food search reaches Open Food Facts through the ship; if it can't, his own foods still come back.
A meal photo is saved at once and read by the Cook in the background; the response never waits for it."""
from datetime import date

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from ... import food_search, kitchen, kitchen_photo, wardrobe
from ...models import Food, GroceryItem, MealLog, Recipe
from ..common import session_dep
from .auth import require_device

router = APIRouter(dependencies=[Depends(require_device)])


class FoodIn(BaseModel):
    name: str = Field(max_length=200)
    brand: str = Field(default="", max_length=120)
    code: str = Field(default="", max_length=40)
    kj_100g: float = 0
    protein_100g: float = 0
    carbs_100g: float = 0
    fat_100g: float = 0
    serving_g: float | None = None
    serving_label: str = Field(default="", max_length=60)
    source: str = "off"


class LogIn(BaseModel):
    client_id: str = Field(default="", max_length=120)
    day: date | None = None
    meal: str | None = None
    food_id: int | None = None
    food: FoodIn | None = None
    grams: float | None = None
    servings: float | None = None
    recipe_id: int | None = None
    portion: float | None = None
    name: str = Field(default="", max_length=200)
    kj: float | None = None
    protein_g: float | None = None
    carbs_g: float | None = None
    fat_g: float | None = None


class LogChange(BaseModel):
    meal: str | None = None
    grams: float | None = None
    archived: bool | None = None
    accept: bool | None = None  # a photo guess: count it now
    portion: float | None = None
    name: str | None = Field(default=None, max_length=200)
    kj: float | None = None


class PhotoIn(BaseModel):
    client_id: str = Field(default="", max_length=120)
    photo: str = Field(min_length=1, max_length=6_000_000)  # base64 the phone has already shrunk
    meal: str | None = None
    day: date | None = None


class PlanIn(BaseModel):
    recipe_id: int | None = None
    serves: float = 1


class GroceryIn(BaseModel):
    client_id: str = Field(default="", max_length=120)
    name: str = Field(max_length=200)
    amount: str = Field(default="", max_length=60)


class GroceryChange(BaseModel):
    ticked: bool | None = None
    archived: bool | None = None


class FoodChange(BaseModel):
    favourite: bool | None = None
    archived: bool | None = None
    name: str | None = Field(default=None, max_length=200)
    kj_100g: float | None = None
    protein_100g: float | None = None
    carbs_100g: float | None = None
    fat_100g: float | None = None
    serving_g: float | None = None
    serving_label: str | None = Field(default=None, max_length=60)


class SaveMeal(BaseModel):
    name: str = Field(max_length=200)
    meal: str
    day: date | None = None


class ProfileIn(BaseModel):
    height_cm: float | None = None
    weight_kg: float | None = None
    birth_year: int | None = None
    body: str | None = None
    activity: str | None = None
    override_kj: int | None = None
    evening_check: bool | None = None


def _fail(error: Exception) -> HTTPException:
    return HTTPException(404 if isinstance(error, LookupError) else 422, str(error))


@router.get("/api/v2/kitchen")
def get_kitchen(session: Session = Depends(session_dep)) -> dict:
    return kitchen.screen(session)


@router.put("/api/v2/kitchen/profile")
def put_profile(body: ProfileIn, session: Session = Depends(session_dep)) -> dict:
    try:
        kitchen.set_profile(session, body.model_dump(exclude_unset=True))
    except ValueError as error:
        raise _fail(error) from error
    return kitchen.screen(session)


@router.get("/api/v2/kitchen/foods/search")
async def search_foods(q: str, session: Session = Depends(session_dep)) -> dict:
    query = q.strip()[:80]
    own = [kitchen.food_json(row) for row in kitchen.own_foods(session, query)]
    if len(query) < 2:
        return {"foods": own, "reached": True}
    try:
        found = await food_search.search(query)
    except Exception:  # Open Food Facts is a nice-to-have; quick add and his own foods still work
        return {"foods": own, "reached": False}
    codes = {food["code"] for food in own if food["code"]}
    return {"foods": own + [{**food, "id": None, "favourite": False, "last_grams": None}
                            for food in found if food["code"] not in codes], "reached": True}


@router.get("/api/v2/kitchen/foods/barcode/{code}")
async def food_by_barcode(code: str, session: Session = Depends(session_dep)) -> dict:
    code = code.strip()[:40]
    known = session.exec(select(Food).where(Food.code == code)).first() if code else None
    if known:
        return {"food": kitchen.food_json(known)}
    try:
        found = await food_search.barcode(code)
    except Exception as error:
        raise HTTPException(502, "Open Food Facts couldn't be reached. Quick add works.") from error
    if not found:
        raise HTTPException(404, "That barcode isn't in Open Food Facts yet.")
    return {"food": {**found, "id": None, "favourite": False, "last_grams": None}}


@router.post("/api/v2/kitchen/foods")
def add_food(body: FoodIn, session: Session = Depends(session_dep)) -> dict:
    try:
        row = kitchen.save_food(session, body.model_dump(), source="own" if body.source == "own" else "off")
    except ValueError as error:
        raise _fail(error) from error
    return kitchen.food_json(row)


@router.patch("/api/v2/kitchen/foods/{food_id}")
def change_food(food_id: int, body: FoodChange, session: Session = Depends(session_dep)) -> dict:
    row = session.get(Food, food_id)
    if row is None:
        raise HTTPException(404, "That food isn't on the ship.")
    try:
        kitchen.update_food(session, row, body.model_dump(exclude_unset=True))
    except ValueError as error:
        raise _fail(error) from error
    return kitchen.screen(session)


@router.post("/api/v2/kitchen/log")
def log_food(body: LogIn, session: Session = Depends(session_dep)) -> dict:
    data = body.model_dump()
    if body.food is not None:
        data["food"] = body.food.model_dump()
    try:
        kitchen.log(session, data)
    except (ValueError, LookupError) as error:
        raise _fail(error) from error
    return kitchen.screen(session)


@router.patch("/api/v2/kitchen/log/{entry_id}")
def change_log(entry_id: int, body: LogChange, session: Session = Depends(session_dep)) -> dict:
    row = session.get(MealLog, entry_id)
    if row is None:
        raise HTTPException(404, "That entry isn't on the ship.")
    try:
        if body.accept:
            kitchen.accept(session, row, body.portion or 1, body.name, body.kj)
        kitchen.edit_entry(session, row, body.model_dump(exclude_unset=True, include={"meal", "grams", "archived"}))
    except ValueError as error:
        raise _fail(error) from error
    return kitchen.screen(session)


@router.post("/api/v2/kitchen/photo")
def add_photo(body: PhotoIn, background: BackgroundTasks, session: Session = Depends(session_dep)) -> dict:
    try:
        row = kitchen.add_photo(session, body.model_dump())
    except ValueError as error:
        raise _fail(error) from error
    if row.ai_state == "reading":
        background.add_task(kitchen_photo.reading_job)
    return kitchen.screen(session)


@router.get("/api/v2/kitchen/photos/{name}")
def get_photo(name: str):
    path = wardrobe.photo_path(name, kitchen_photo.photo_dir())
    if path is None:
        raise HTTPException(404, "Photo not found")
    return FileResponse(path, headers={"Cache-Control": "private, max-age=31536000, immutable"})


@router.put("/api/v2/kitchen/plan/{day}")
def put_plan(day: date, body: PlanIn, session: Session = Depends(session_dep)) -> dict:
    try:
        kitchen.set_plan(session, day, body.recipe_id, body.serves)
    except (ValueError, LookupError) as error:
        raise _fail(error) from error
    return kitchen.screen(session)


@router.post("/api/v2/kitchen/groceries")
def add_grocery(body: GroceryIn, session: Session = Depends(session_dep)) -> dict:
    try:
        kitchen.add_grocery(session, body.name, body.amount, body.client_id)
    except ValueError as error:
        raise _fail(error) from error
    return kitchen.screen(session)


@router.patch("/api/v2/kitchen/groceries/{item_id}")
def change_grocery(item_id: int, body: GroceryChange, session: Session = Depends(session_dep)) -> dict:
    row = session.get(GroceryItem, item_id)
    if row is None:
        raise HTTPException(404, "That line isn't on the list.")
    kitchen.change_grocery(session, row, body.model_dump(exclude_unset=True))
    return kitchen.screen(session)


@router.post("/api/v2/kitchen/groceries/clear-ticked")
def clear_ticked(session: Session = Depends(session_dep)) -> dict:
    kitchen.clear_ticked(session)
    return kitchen.screen(session)


@router.post("/api/v2/kitchen/meals")
def save_meal(body: SaveMeal, session: Session = Depends(session_dep)) -> dict:
    try:
        kitchen.save_meal_from_log(session, body.day or kitchen._today(session), body.meal, body.name)
    except ValueError as error:
        raise _fail(error) from error
    return kitchen.screen(session)


@router.delete("/api/v2/kitchen/meals/{recipe_id}")
def remove_meal(recipe_id: int, session: Session = Depends(session_dep)) -> dict:
    row = session.get(Recipe, recipe_id)
    if row is not None and not row.archived:
        row.archived = True  # kept, just hidden
        session.add(row)
        session.commit()
    return kitchen.screen(session)
