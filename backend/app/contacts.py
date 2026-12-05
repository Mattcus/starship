"""The contact book on the phone, shared by the Shuttle and Comms (Phase 2, slice B). Rules only.

People brought in from Apple Contacts carry client_id "apple:<identifier>", so bringing the same person in
twice updates nothing and makes no copy. Details added in Starship are never written back to Apple Contacts.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlmodel import Session, select

from . import shuttle
from .models import Contact, Opportunity

KINDS = {"client", "collaborator", "journalist", "peer", "other"}
EDITABLE = {"name", "organisation", "field", "role", "contact_type", "email", "notes", "relationship_status"}


def _aware(moment: datetime | None) -> datetime | None:
    if moment is None:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _links(contact: Contact) -> list[str]:
    try:
        links = json.loads(contact.links or "[]")
    except ValueError:
        return []
    return [str(link) for link in links if isinstance(link, str)] if isinstance(links, list) else []


def row(contact: Contact, opportunity_count: int = 0) -> dict:
    last = _aware(contact.last_contacted)
    return {"id": contact.id, "name": contact.name, "organisation": contact.organisation, "role": contact.role,
            "field": contact.field, "kind": contact.contact_type or "other",
            "last_contacted": last.isoformat() if last else None, "opportunities": opportunity_count,
            "from_apple": contact.client_id.startswith("apple:")}


def book(session: Session) -> dict:
    counts: dict[int, int] = {}
    for item in session.exec(select(Opportunity).where(Opportunity.contact_id.is_not(None))).all():
        counts[item.contact_id] = counts.get(item.contact_id, 0) + 1
    people = sorted(session.exec(select(Contact)).all(), key=lambda person: person.name.lower())
    return {"contacts": [row(person, counts.get(person.id, 0)) for person in people]}


def detail(session: Session, contact: Contact) -> dict:
    linked = session.exec(select(Opportunity).where(Opportunity.contact_id == contact.id)).all()
    return {**row(contact, len(linked)), "email": contact.email, "notes": contact.notes, "links": _links(contact),
            "relationship_status": contact.relationship_status,
            "opportunity_list": [{"id": item.id, "title": item.title, "phone_stage": shuttle.phone_stage(item),
                                  "stage_label": shuttle.STAGES[shuttle.phone_stage(item)][0]}
                                 for item in sorted(linked, key=lambda item: _aware(item.updated_at), reverse=True)]}


def add(session: Session, *, name: str, client_id: str = "", links: list[str] | None = None, **fields) -> Contact:
    """Add a person. A resend (or bringing the same Apple contact in again) returns the one already saved."""
    if client_id:
        existing = session.exec(select(Contact).where(Contact.client_id == client_id)).first()
        if existing:
            return existing
    kind = fields.pop("contact_type", "other")
    contact = Contact(name=name.strip(), client_id=client_id, contact_type=kind if kind in KINDS else "other",
                      links=json.dumps([link for link in (links or []) if link][:10]),
                      source="import:apple" if client_id.startswith("apple:") else "manual",
                      **{key: value.strip() for key, value in fields.items() if key in EDITABLE and isinstance(value, str)})
    contact.updated_at = datetime.now(timezone.utc)
    session.add(contact)
    session.commit()
    session.refresh(contact)
    return contact


def edit(session: Session, contact: Contact, changes: dict) -> Contact:
    for key, value in changes.items():
        if value is None:
            continue
        if key == "links":
            contact.links = json.dumps([str(link) for link in value if link][:10])
        elif key == "contact_type":
            contact.contact_type = value if value in KINDS else "other"
        elif key in EDITABLE:
            setattr(contact, key, value.strip() if isinstance(value, str) else value)
    contact.updated_at = datetime.now(timezone.utc)
    session.add(contact)
    session.commit()
    session.refresh(contact)
    return contact


def contacted(session: Session, contact: Contact, when: datetime | None = None) -> Contact:
    contact.last_contacted = when or datetime.now(timezone.utc)
    if contact.relationship_status == "new":
        contact.relationship_status = "in_touch"
    contact.updated_at = datetime.now(timezone.utc)
    session.add(contact)
    session.commit()
    session.refresh(contact)
    return contact


def link(session: Session, opportunity: Opportunity, contact: Contact | None) -> Opportunity:
    """Who an opportunity is with. None unlinks."""
    opportunity.contact_id = contact.id if contact else None
    if contact and not opportunity.organisation and contact.organisation:
        opportunity.organisation = contact.organisation
    session.add(opportunity)
    session.commit()
    session.refresh(opportunity)
    return opportunity
