"""Every room's crew seat, filled the same way (decision D16). Plain rules, no AI.

A room that is switched on always has its crew member. If the seat is empty, a member is brought aboard
with the seat's default name, job title and brief. Marcus can change their name and look like anyone else's.
Seats in dimmed or switched-off rooms wait until the room is switched on.

Never overwrites: a seated member keeps their name, role and look, and an existing member already holding
the seat (Eleanor, Clara, Maya, or an Opportunities Officer Marcus named) is used rather than a new one.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlmodel import Session, select

from . import scout, tools
from .models import CrewMember, Room


@dataclass(frozen=True)
class Seat:
    name: str  # the default name; Marcus can change it
    title: str  # the job title shown under their name
    personality: str
    description: str


SEATS: dict[str, Seat] = {
    "navigator": Seat("Nova", "Navigator", "Calm, exact and protective of family time and quiet hours.",
                      "The ship's Navigator, in Navigation. Looks after the calendar: fits time requests from every room, "
                      "spots clashes, and protects family time and quiet hours. Proposes calendar changes; Marcus approves every one."),
    "project_lead": Seat("Eleanor", "Project Lead", "Organised, encouraging and practical.",
                         "The ship's Project Lead, in the Studio. Keeps creative projects moving: next missions, deadlines and quests."),
    "comms_officer": Seat("Clara", "Comms Officer", "Bright, warm and to the point.",
                          "The ship's Comms Officer, in Comms. Looks after posts, channels and publicity ideas."),
    scout.SEAT: Seat("Juno", scout.TITLE, scout.PERSONALITY, scout.DESCRIPTION),
    "quartermaster": Seat("Quinn", "Quartermaster", "Steady, plain-spoken and never preachy about money.",
                          "The ship's Quartermaster, in the Vault. Looks after money: income streams, invoices, paid work and "
                          "freedom milestones. Never invents amounts; Marcus fills those in."),
    "coach": Seat("Rafe", "Coach", "Upbeat, firm and realistic about energy.",
                  "The ship's Coach, in the Gym. Looks after workouts, training plans and build tracking."),
    "cook": Seat("Remy", "Cook", "Warm, practical and never judgemental about food.",
                 "The ship's Cook, in the Kitchen. Looks after meals, the energy budget, meal plans and groceries."),
    "stylist": Seat("Sasha", "Stylist", "Confident, kind and quick.",
                    "The ship's Stylist, in the Wardrobe. Looks after clothes, outfits for events and the weather, and wardrobe gaps."),
    "steward": Seat("Hugo", "Steward", "Thoughtful, reliable and good with people.",
                    "The ship's Steward, in Quarters. Looks after family, friends, home, trips and life admin."),
    "rec_officer": Seat("Kit", "Rec Officer", "Playful, curious and good at switching off.",
                        "The ship's Rec Officer, in the Rec Room. Looks after downtime: games, films, books and fun plans."),
    "wellbeing_officer": Seat("Maya", "Wellbeing Officer", "Gentle, honest and steady.",
                              "The ship's Wellbeing Officer, in the Observatory. Looks after rest, mood and the bigger picture."),
    "librarian": Seat("Iris", "Librarian", "Patient, curious and encouraging.",
                      "The ship's Librarian, in the Library. Looks after learning: skills, the learning list and practice."),
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _template(session: Session) -> CrewMember | None:
    return session.exec(select(CrewMember).where(CrewMember.active.is_(True)).order_by(CrewMember.id)).first()


def _colour(room: Room) -> str:
    try:
        return json.loads(room.theme or "{}").get("colour", "")
    except (TypeError, ValueError, AttributeError):
        return ""


def member_for(session: Session, room: Room) -> CrewMember | None:
    """Who sits in this room now: the one the room points at if they are still aboard, else anyone holding the seat."""
    member = session.get(CrewMember, room.crew_member_id) if room.crew_member_id else None
    if member is not None and member.active:
        return member
    if not room.crew_seat:
        return None
    return session.exec(select(CrewMember).where(CrewMember.seat == room.crew_seat, CrewMember.active.is_(True))
                        .order_by(CrewMember.id)).first()


def fill(session: Session) -> list[str]:
    """Seat a crew member in every room that is on. Returns the names brought aboard. Safe to run any number of times."""
    added = []
    for room in session.exec(select(Room).order_by(Room.position)).all():
        if room.state != "on" or not room.crew_seat:
            continue
        member = member_for(session, room)
        if member is None:
            seat = SEATS.get(room.crew_seat)
            if seat is None:
                continue
            template = _template(session)
            member = tools.create_crew_member(session, CrewMember(
                name=seat.name, role=seat.title, personality=seat.personality, description=seat.description,
                color=_colour(room), backend=template.backend if template else "ollama",
                model_name=template.model_name if template else "", seat=room.crew_seat, home_room=room.key, roams=False))
            added.append(member.name)
        if not member.home_room:
            member.home_room = room.key
            session.add(member)
        if room.crew_member_id != member.id:
            room.crew_member_id, room.updated_at = member.id, _now()
            session.add(room)
    session.commit()
    return added
