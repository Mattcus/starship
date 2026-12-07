"""The Quarters for the iPhone app (Phase 5). Every write is Marcus's own tap and safe to repeat from the offline queue."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from ... import quarters
from ...models import AdminItem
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
