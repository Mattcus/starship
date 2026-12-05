"""The Shuttle on the phone: the opportunity pipeline by stage, moving things along, and the follow-up rule.

The server's stages stay as they are. The phone shows the design's names over them (Phase 2, slice A):
Found (new), Shortlisted (interested), Drafting, Sent (applied), Follow-up, then Won / Lost / Parked,
with anything else that closed (deadline passed, not interested) kept under Closed.
No AI here: adding by hand, moving, outcomes and the follow-up reminder are all plain rules.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlmodel import Session, select

from . import applications, crew_life, opportunity_cards
from .models import Contact, Opportunity

FOLLOW_UP_DAYS = 7
CLOSED_SHOWN = 20  # finished stages only need the latest few on the phone

# Phone stage → (label, is it still open?)
STAGES: dict[str, tuple[str, bool]] = {
    "found": ("Found", True),
    "shortlisted": ("Shortlisted", True),
    "drafting": ("Drafting", True),
    "sent": ("Sent", True),
    "follow_up": ("Follow-up", True),
    "won": ("Won", False),
    "lost": ("Lost", False),
    "parked": ("Parked", False),
    "closed": ("Closed", False),
}
# Where a move on the phone puts the record on the server.
MOVES = {"found": "new", "shortlisted": "interested", "drafting": "drafting", "sent": "applied", "follow_up": "follow_up"}
OPEN_SERVER = {server: phone for phone, server in MOVES.items()}
LOST = {"rejected", "no_reply", "withdrawn"}
CLOSED_SERVER = {"closed", "declined", "archived"}


def _aware(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def phone_stage(item: Opportunity) -> str:
    if item.pipeline_stage in OPEN_SERVER:
        return OPEN_SERVER[item.pipeline_stage]
    reason = item.closed_reason or ""
    if reason == "won":
        return "won"
    if reason in LOST:
        return "lost"
    if reason == "not_available" or (item.pipeline_stage == "archived" and item.revisit_on):
        return "parked"
    return "closed"


def follow_up_due(item: Opportunity, now: datetime) -> bool:
    """Sent (or already followed up) a week ago with nothing since."""
    return item.pipeline_stage in {"applied", "follow_up"} and now - _aware(item.updated_at) >= timedelta(days=FOLLOW_UP_DAYS)


def _row(item: Opportunity, checks: dict, today: date, now: datetime) -> dict:
    sent_days = (now - _aware(item.updated_at)).days if item.pipeline_stage in {"applied", "follow_up"} else None
    return {**opportunity_cards.card(item, checks.get(item.id), today), "phone_stage": phone_stage(item),
            "follow_up_due": follow_up_due(item, now), "days_waiting": sent_days,
            "outcome_value_cents": item.outcome_value_cents, "revisit_on": item.revisit_on.isoformat() if item.revisit_on else None}


def board(session: Session, now: datetime | None = None) -> dict:
    """Every stage with its opportunities, in one response for the Shuttle screen."""
    now = now or datetime.now(timezone.utc)
    today = crew_life.local_today(session)
    checks = applications.time_checks(session, now, today)
    grouped: dict[str, list[Opportunity]] = {key: [] for key in STAGES}
    for item in session.exec(select(Opportunity)).all():
        grouped[phone_stage(item)].append(item)
    stages = []
    for key, (label, is_open) in STAGES.items():
        rows = grouped[key]
        if is_open:
            ordered = opportunity_cards._ordered(rows, today)
        else:
            ordered = sorted(rows, key=lambda row: _aware(row.updated_at), reverse=True)[:CLOSED_SHOWN]
        stages.append({"key": key, "label": label, "open": is_open, "count": len(rows),
                       "items": [_row(item, checks, today, now) for item in ordered]})
    waiting = [row["id"] for stage in stages for row in stage["items"] if row["follow_up_due"]]
    return {"stages": stages, "follow_ups": waiting, "results": applications.results(session)}


def detail(session: Session, item: Opportunity, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    contact = session.get(Contact, item.contact_id) if item.contact_id else None
    return {
        **opportunity_cards.brief(session, item),
        "phone_stage": phone_stage(item), "follow_up_due": follow_up_due(item, now),
        "days_waiting": (now - _aware(item.updated_at)).days if item.pipeline_stage in {"applied", "follow_up"} else None,
        "contact": {"id": contact.id, "name": contact.name, "organisation": contact.organisation} if contact else None,
        "pitch_draft": item.pitch_draft, "cover_letter_draft": item.cover_letter_draft,
        "closed_reason": item.closed_reason, "outcome_note": item.outcome_note, "outcome_value_cents": item.outcome_value_cents,
        "revisit_on": item.revisit_on.isoformat() if item.revisit_on else None,
    }


def move(session: Session, item: Opportunity, to: str) -> Opportunity:
    """Put it in an open stage. Safe to resend. Bringing back something closed keeps it open, as the web app does."""
    if to not in MOVES:
        raise ValueError("Choose found, shortlisted, drafting, sent or follow-up.")
    target = MOVES[to]
    if item.pipeline_stage == target and target != "follow_up":
        return item  # following up again restarts the week, so that one always saves
    if item.pipeline_stage in CLOSED_SERVER:
        item.closed_reason, item.stage_before_close, item.revisit_on = "", "", None
        item.outcome_on, item.outcome_value_cents, item.outcome_note = None, None, ""
        item.auto_close_off = True
    if item.pipeline_stage == "new" and target != "new":
        item.recommendation_feedback = "useful"  # teaches the scoring, like "Interested" on the web deck
    item.pipeline_stage = target
    item.updated_at = datetime.now(timezone.utc)
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


DRAFT_FIELDS = {"pitch": "pitch_draft", "cover_letter": "cover_letter_draft"}


def save_draft(session: Session, item: Opportunity, kind: str, text: str) -> Opportunity:
    """Keep a pitch or cover-letter draft. Writing one for something only found or shortlisted moves it to Drafting."""
    setattr(item, DRAFT_FIELDS[kind], text.strip())
    if text.strip() and item.pipeline_stage in {"new", "interested"}:
        if item.pipeline_stage == "new":
            item.recommendation_feedback = "useful"  # as moving it on by hand does
        item.pipeline_stage = "drafting"
    item.updated_at = datetime.now(timezone.utc)
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


def add(session: Session, *, title: str, client_id: str = "", **fields) -> Opportunity:
    """Marcus adds one himself. It goes straight to Shortlisted: he chose it. A resent offline add is saved once."""
    if client_id:
        existing = session.exec(select(Opportunity).where(Opportunity.client_id == client_id)).first()
        if existing:
            return existing
    item = Opportunity(title=title.strip(), client_id=client_id, pipeline_stage="interested", source="manual",
                       recommendation_feedback="useful", **{key: value for key, value in fields.items() if value not in (None, "")})
    item.room, item.track = "shuttle", "creative"
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


def follow_up_candidates(session: Session, now: datetime) -> list[dict]:
    """Bridge suggestions: follow up on anything sent a week ago with no news. The Bridge's scoring and budget decide if it shows."""
    found = []
    rows = session.exec(select(Opportunity).where(Opportunity.pipeline_stage.in_(["applied", "follow_up"]))).all()
    for item in sorted(rows, key=lambda row: _aware(row.updated_at))[:2]:
        if not follow_up_due(item, now):
            continue
        waited = (now - _aware(item.updated_at)).days
        again = item.pipeline_stage == "follow_up"
        found.append({"key": f"follow-up-{item.id}-{_aware(item.updated_at).date().isoformat()}", "kind": "follow_up", "track": "creative",
                      "base": 50.0 + min(15.0, (waited - FOLLOW_UP_DAYS) * 2.0),
                      "title": f"{'Chase again' if again else 'Follow up'}: {item.title}",
                      "detail": f"{'Followed up' if again else 'Sent'} {waited} days ago, no reply yet" + (f" · {item.organisation}" if item.organisation else ""),
                      "room": "shuttle", "opportunity_id": item.id, "bonus": 0.0})
    return found


def followed_up(session: Session, item: Opportunity) -> Opportunity:
    """Done on a follow-up suggestion: it moves to Follow-up and the week starts again."""
    if item.pipeline_stage in {"applied", "follow_up"}:
        item.pipeline_stage = "follow_up"
        item.updated_at = datetime.now(timezone.utc)
        session.add(item)
        session.commit()
        session.refresh(item)
    return item
