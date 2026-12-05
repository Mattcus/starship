"""The contact book for the iPhone app. Every write is safe to repeat from the offline queue."""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session

from ... import contacts, shuttle
from ...models import Contact, Opportunity
from ..common import session_dep
from .auth import require_device

router = APIRouter(dependencies=[Depends(require_device)])


class NewContact(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    organisation: str = Field(default="", max_length=200)
    role: str = Field(default="", max_length=200)
    field: str = Field(default="", max_length=200)
    contact_type: str = "other"
    email: str = Field(default="", max_length=320)
    notes: str = Field(default="", max_length=4000)
    links: list[str] = Field(default_factory=list, max_length=10)
    client_id: str = Field(default="", max_length=120)


class ContactChange(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    organisation: str | None = Field(default=None, max_length=200)
    role: str | None = Field(default=None, max_length=200)
    field: str | None = Field(default=None, max_length=200)
    contact_type: str | None = None
    email: str | None = Field(default=None, max_length=320)
    notes: str | None = Field(default=None, max_length=4000)
    links: list[str] | None = Field(default=None, max_length=10)


class Contacted(BaseModel):
    at: datetime | None = None  # when the phone recorded it, so a late sync keeps the right day


class LinkBody(BaseModel):
    contact_id: int | None = None


def _contact(session: Session, contact_id: int) -> Contact:
    contact = session.get(Contact, contact_id)
    if contact is None:
        raise HTTPException(404, "Contact not found")
    return contact


@router.get("/api/v2/contacts")
def get_book(session: Session = Depends(session_dep)):
    return contacts.book(session)


@router.post("/api/v2/contacts", status_code=201)
def add_contact(body: NewContact, session: Session = Depends(session_dep)):
    if body.contact_type not in contacts.KINDS:
        raise HTTPException(422, "Unknown kind of contact")
    return contacts.detail(session, contacts.add(session, **body.model_dump()))


@router.get("/api/v2/contacts/{contact_id}")
def get_contact(contact_id: int, session: Session = Depends(session_dep)):
    return contacts.detail(session, _contact(session, contact_id))


@router.patch("/api/v2/contacts/{contact_id}")
def edit_contact(contact_id: int, body: ContactChange, session: Session = Depends(session_dep)):
    if body.contact_type is not None and body.contact_type not in contacts.KINDS:
        raise HTTPException(422, "Unknown kind of contact")
    return contacts.detail(session, contacts.edit(session, _contact(session, contact_id), body.model_dump(exclude_unset=True)))


@router.post("/api/v2/contacts/{contact_id}/contacted")
def mark_contacted(contact_id: int, body: Contacted, session: Session = Depends(session_dep)):
    return contacts.detail(session, contacts.contacted(session, _contact(session, contact_id), body.at))


@router.put("/api/v2/shuttle/opportunities/{opportunity_id}/contact")
def link_contact(opportunity_id: int, body: LinkBody, session: Session = Depends(session_dep)):
    item = session.get(Opportunity, opportunity_id)
    if item is None:
        raise HTTPException(404, "Opportunity not found")
    person = _contact(session, body.contact_id) if body.contact_id is not None else None
    return shuttle.detail(session, contacts.link(session, item, person))
