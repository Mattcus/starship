"""The bio library on the phone (Phase 2, slice C): what pitch and cover-letter drafts are written from.

The same profile and credits the web app edits. Plain edits, no AI. A credit "hidden from pitches" is kept,
just left out of drafts (use_in_pitches = False).
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlmodel import Session, select

from .models import Credit, UserProfile

PROFILE_FIELDS = ("name", "bio", "skills", "portfolio_links", "tone_preferences")
CREDIT_KINDS = ("film", "tv", "theatre", "game", "music", "commercial", "other")
CREDIT_FIELDS = {"title", "role", "kind", "organisation", "year", "link", "notes", "use_in_pitches"}


def profile(session: Session) -> UserProfile:
    row = session.get(UserProfile, 1)
    if row is None:
        row = UserProfile()
        session.add(row)
        session.commit()
        session.refresh(row)
    return row


def credit_row(credit: Credit) -> dict:
    return {"id": credit.id, "title": credit.title, "role": credit.role, "kind": credit.kind or "other",
            "organisation": credit.organisation, "year": credit.year, "link": credit.link, "notes": credit.notes,
            "use_in_pitches": credit.use_in_pitches}


def library(session: Session) -> dict:
    me = profile(session)
    credits = session.exec(select(Credit).order_by(Credit.year.desc(), Credit.id.desc())).all()
    return {"profile": {field: getattr(me, field) for field in PROFILE_FIELDS},
            "credits": [credit_row(row) for row in credits]}


def edit_profile(session: Session, changes: dict) -> UserProfile:
    me = profile(session)
    for key, value in changes.items():
        if key in PROFILE_FIELDS and value is not None:
            setattr(me, key, value.strip())
    me.updated_at = datetime.now(timezone.utc)
    session.add(me)
    session.commit()
    session.refresh(me)
    return me


def add_credit(session: Session, *, title: str, client_id: str = "", **fields) -> Credit:
    if client_id:
        existing = session.exec(select(Credit).where(Credit.client_id == client_id)).first()
        if existing:
            return existing
    credit = Credit(title=title.strip(), client_id=client_id, **{key: value for key, value in fields.items() if key in CREDIT_FIELDS})
    session.add(credit)
    session.commit()
    session.refresh(credit)
    return credit


def edit_credit(session: Session, credit: Credit, changes: dict) -> Credit:
    for key, value in changes.items():
        if key in CREDIT_FIELDS and (value is not None or key == "year"):
            setattr(credit, key, value.strip() if isinstance(value, str) else value)
    credit.updated_at = datetime.now(timezone.utc)
    session.add(credit)
    session.commit()
    session.refresh(credit)
    return credit
