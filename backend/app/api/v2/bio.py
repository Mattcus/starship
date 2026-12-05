"""The bio library for the iPhone app: profile and past credits. Every write is safe to repeat from the offline queue."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session

from ... import bio
from ...models import Credit
from ..common import session_dep
from .auth import require_device

router = APIRouter(dependencies=[Depends(require_device)])


class ProfileChange(BaseModel):
    name: str | None = Field(default=None, max_length=160)
    bio: str | None = Field(default=None, max_length=4000)
    skills: str | None = Field(default=None, max_length=4000)
    portfolio_links: str | None = Field(default=None, max_length=4000)
    tone_preferences: str | None = Field(default=None, max_length=600)


class NewCredit(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    role: str = Field(default="", max_length=200)
    kind: str = "other"
    organisation: str = Field(default="", max_length=200)
    year: int | None = Field(default=None, ge=1950, le=2100)
    link: str = Field(default="", max_length=500)
    notes: str = Field(default="", max_length=2000)
    use_in_pitches: bool = True
    client_id: str = Field(default="", max_length=80)


class CreditChange(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=240)
    role: str | None = Field(default=None, max_length=200)
    kind: str | None = None
    organisation: str | None = Field(default=None, max_length=200)
    year: int | None = Field(default=None, ge=1950, le=2100)
    link: str | None = Field(default=None, max_length=500)
    notes: str | None = Field(default=None, max_length=2000)
    use_in_pitches: bool | None = None


@router.get("/api/v2/bio")
def get_library(session: Session = Depends(session_dep)):
    return bio.library(session)


@router.patch("/api/v2/bio")
def edit_profile(body: ProfileChange, session: Session = Depends(session_dep)):
    bio.edit_profile(session, body.model_dump(exclude_unset=True))
    return bio.library(session)


@router.post("/api/v2/bio/credits", status_code=201)
def add_credit(body: NewCredit, session: Session = Depends(session_dep)):
    if body.kind not in bio.CREDIT_KINDS:
        raise HTTPException(422, "Unknown kind of credit")
    return bio.credit_row(bio.add_credit(session, **body.model_dump()))


@router.patch("/api/v2/bio/credits/{credit_id}")
def edit_credit(credit_id: int, body: CreditChange, session: Session = Depends(session_dep)):
    credit = session.get(Credit, credit_id)
    if credit is None:
        raise HTTPException(404, "Credit not found")
    if body.kind is not None and body.kind not in bio.CREDIT_KINDS:
        raise HTTPException(422, "Unknown kind of credit")
    return bio.credit_row(bio.edit_credit(session, credit, body.model_dump(exclude_unset=True)))
