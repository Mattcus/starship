"""The Scout: the crew member in the Shuttle seat (Phase 2, slice D).

Marcus chooses the Scout's name and look. The Scout starts fresh, with the sources the Shuttle already has.
Plain rules run the week, with no AI:
- ranking puts anchor income first, then fit, then effort (least first);
- the picks arrive once a week, for Sunday planning;
- only a deadline before next Sunday comes earlier, as a Bridge suggestion inside the suggestion budget.
Chat with the Scout works like the rest of the crew, and its "shortlist this, park that" proposals need approval.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone

from sqlmodel import Session, select

from . import applications, crew_life, shuttle, tools
from .models import CrewMember, Opportunity, Room

SEAT = "scout"  # the stored seat key stays "scout"; Marcus sees the title below
TITLE = "Opportunities Officer"
OLD_TITLES = ("Scout",)
ROOM = "shuttle"
PICKS = 5
ANCHOR_FINANCIAL = 4  # score_dimensions "financial" out of 5: enough to anchor income
CANDIDATE_STAGES = ("new", "interested")  # Found and Shortlisted on the phone

PERSONALITY = "Sharp-eyed, upbeat and brief. Brings a short list, not a long one, and says why each one is worth a look."
DESCRIPTION = ("The ship's Opportunities Officer, in the Shuttle. Looks after the opportunity pipeline: ranks what's open with anchor income first, "
               "then fit, then the least effort, and brings the best few to Sunday planning. Proposes shortlisting or parking "
               "opportunities with move_opportunity; Marcus approves every move. Never invents opportunities or details.")


def scout(session: Session) -> CrewMember | None:
    return session.exec(select(CrewMember).where(CrewMember.seat == SEAT, CrewMember.active.is_(True))).first()


def _seat(session: Session, member: CrewMember) -> None:
    room = session.get(Room, ROOM)
    if room is not None and room.crew_member_id != member.id:
        room.crew_member_id, room.crew_seat = member.id, SEAT
        room.updated_at = datetime.now(timezone.utc)
        session.add(room)
        session.commit()


def hire(session: Session, name: str) -> CrewMember:
    """Bring the Scout aboard. There is only ever one: asking again renames the one there is."""
    name = name.strip()[:100]
    if not name:
        raise ValueError("Give your Opportunities Officer a name.")
    existing = scout(session)
    if existing is not None:
        return rename(session, existing, name)
    template = session.exec(select(CrewMember).where(CrewMember.active.is_(True)).order_by(CrewMember.id)).first()
    member = CrewMember(name=name, role=TITLE, personality=PERSONALITY, description=DESCRIPTION,
                        backend=template.backend if template else "ollama", model_name=template.model_name if template else "",
                        seat=SEAT, home_room=ROOM, roams=False)
    member = tools.create_crew_member(session, member)
    _seat(session, member)
    return member


def rename(session: Session, member: CrewMember, name: str) -> CrewMember:
    name = name.strip()[:100]
    if not name:
        raise ValueError("Give your Opportunities Officer a name.")
    if member.name != name:
        member.name = name
        member.updated_at = datetime.now(timezone.utc)
        session.add(member)
        session.commit()
        session.refresh(member)
    _seat(session, member)
    return member


# Ranking

def _financial(item: Opportunity) -> int:
    try:
        value = json.loads(item.score_dimensions or "{}").get("financial")
        return int(value) if value is not None else 0
    except (TypeError, ValueError, AttributeError):
        return 0


def is_anchor(item: Opportunity) -> bool:
    """Steady or substantial pay: the kind of work that anchors income."""
    return _financial(item) >= ANCHOR_FINANCIAL


def fit(item: Opportunity) -> int | None:
    """Fit out of 100. The newer score first; the older 1–5 one scaled up."""
    if item.opportunity_fit_score is not None:
        return item.opportunity_fit_score
    return item.fit_score * 20 if item.fit_score is not None else None


def rank_key(item: Opportunity) -> tuple:
    """Anchor income first, then fit (best first), then effort (least first). Unknowns go last within each."""
    effort = item.estimated_effort_hours
    return (not is_anchor(item), -(fit(item) or 0), effort if effort is not None else float("inf"), item.id or 0)


def ranked(rows: list[Opportunity]) -> list[Opportunity]:
    return sorted(rows, key=rank_key)


def reason(item: Opportunity) -> str:
    """One short line on why it ranks where it does."""
    bits = ["Anchor income"] if is_anchor(item) else []
    score = fit(item)
    if score is not None:
        bits.append(f"fit {score}")
    if item.estimated_effort_hours:
        hours = item.estimated_effort_hours
        bits.append(f"about {hours:g}h" if hours < 24 else f"about {round(hours / 8):g} days")
    return " · ".join(bits) or "Not scored yet"


def ranking_context(session: Session) -> str:
    """The Scout's own order, for its chat: the rule does the ranking, the Scout explains it."""
    rows = ranked(_open(session))[:10]
    lines = [f"{index}. {item.title} (id {item.id}, {shuttle.STAGES[shuttle.phone_stage(item)][0]}): {reason(item)}"
             for index, item in enumerate(rows, 1)]
    return ("Your ranking of what's in Found and Shortlisted (anchor income first, then fit, then least effort):\n"
            + ("\n".join(lines) or "Nothing open right now."))


# The week

def last_sunday(today: date) -> date:
    return today - timedelta(days=(today.weekday() + 1) % 7)


def next_sunday(today: date) -> date:
    return last_sunday(today) + timedelta(days=7)


def _open(session: Session) -> list[Opportunity]:
    return list(session.exec(select(Opportunity).where(Opportunity.pipeline_stage.in_(CANDIDATE_STAGES))).all())


def _aware(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _closes(item: Opportunity, today: date) -> bool:
    return item.deadline is not None and today <= item.deadline < next_sunday(today)


def look(member: CrewMember | None) -> dict | None:
    if member is None:
        return None
    try:
        spec = json.loads(member.avatar_spec or "{}")
    except (TypeError, ValueError):
        spec = {}
    return {"id": member.id, "name": member.name, "role": member.role, "seat": member.seat, "color": member.color,
            "avatar_spec": spec if isinstance(spec, dict) else {}}


def digest(session: Session, now: datetime | None = None) -> dict:
    """This week's picks for Sunday planning: the best few still open in Found and Shortlisted."""
    now = now or datetime.now(timezone.utc)
    today = crew_life.local_today(session)
    week_of = last_sunday(today)
    since = datetime.combine(week_of, datetime.min.time(), tzinfo=timezone.utc) - timedelta(hours=11)  # Melbourne's Sunday
    rows = ranked(_open(session))
    checks = applications.time_checks(session, now, today)
    picks = []
    for item in rows[:PICKS]:
        picks.append({**shuttle._row(item, checks, today, now), "reason": reason(item), "anchor": is_anchor(item),
                      "new_this_week": _aware(item.first_seen_at) >= since, "closes_this_week": _closes(item, today)})
    retitle(session)
    return {"scout": look(scout(session)), "week_of": week_of.isoformat(), "open": len(rows),
            "new_this_week": sum(_aware(item.first_seen_at) >= since for item in rows),
            "closing": [item.id for item in rows if _closes(item, today)], "picks": picks}


def stand_down(session: Session) -> None:
    """Marcus chooses someone else: the current one steps out of the Shuttle seat. Never deleted: their chats stay."""
    member = scout(session)
    if member is None:
        return
    member.active = False
    member.updated_at = datetime.now(timezone.utc)
    session.add(member)
    room = session.get(Room, ROOM)
    if room is not None and room.crew_member_id == member.id:
        room.crew_member_id = None
        room.updated_at = datetime.now(timezone.utc)
        session.add(room)
    session.commit()


def retitle(session: Session) -> None:
    """One brought aboard as "Scout" takes the job title. Only the old default is changed, never a role Marcus wrote."""
    member = scout(session)
    if member is not None and member.role in OLD_TITLES:
        member.role, member.description = TITLE, DESCRIPTION
        member.updated_at = datetime.now(timezone.utc)
        session.add(member)
        session.commit()


def bridge_candidates(session: Session, today: date) -> list[dict]:
    """On Sunday, one "picks are in" line. On other days, only a deadline before next Sunday. The Bridge's budget decides."""
    member = scout(session)
    rows = ranked(_open(session))
    if not rows:
        return []
    found = []
    if today.weekday() == 6:
        if member is not None:
            best = rows[0]
            found.append({"key": f"scout-picks-{today.isoformat()}", "kind": "scout", "track": "creative", "base": 55.0,
                          "title": f"{member.name}'s picks are in",
                          "detail": f"{min(PICKS, len(rows))} to look at for the week · best: {best.title}",
                          "room": ROOM, "bonus": 0.0})
        return found
    for item in [row for row in rows if _closes(row, today)][:2]:
        days = (item.deadline - today).days
        when = "today" if days == 0 else "tomorrow" if days == 1 else f"in {days} days"
        found.append({"key": f"scout-deadline-{item.id}-{item.deadline.isoformat()}", "kind": "deadline", "track": "creative",
                      "base": 50.0 + max(0, 6 - days) * 4.0, "title": f"Closes {when}: {item.title}",
                      "detail": " · ".join(bit for bit in (f"{member.name} spotted it" if member else "", reason(item)) if bit),
                      "room": ROOM, "opportunity_id": item.id, "bonus": 0.0})
    return found
