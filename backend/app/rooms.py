"""Starship 2.0 rooms: the 13 seeded rooms, crew seats, and the rules that place records in a room and track.

Everything here is plain rules (no AI) and additive: seeding never overwrites a row that exists,
and the backfill only fills records whose room is still empty.
"""
from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass

from sqlmodel import Session, select

from . import schedule
from .models import (CalendarEvent, Commitment, Contact, CrewMember, Goal, Invoice, Memory, Nudge, Opportunity, Project,
                     ProjectTask, ProposedBlock, ReceivedIncome, Room)


@dataclass(frozen=True)
class RoomSeed:
    key: str
    name: str
    seat: str | None
    state: str
    modules: tuple[str, ...]
    colour: str


# Design-doc order (docs/design.md §4). Rooms with real data in Phase 0 start on; the rest start dimmed,
# so they show faded on the carousel until each one is set up.
ROOMS: tuple[RoomSeed, ...] = (
    RoomSeed("bridge", "Bridge", None, "on", ("bridge",), "#F5B83D"),
    RoomSeed("navigation", "Navigation", "navigator", "on", ("events",), "#3DA5F5"),
    RoomSeed("studio", "Studio", "project_lead", "on", ("quests", "missions"), "#B05CF5"),
    RoomSeed("comms", "Comms", "comms_officer", "dimmed", ("setup",), "#F55C9B"),
    RoomSeed("shuttle", "Shuttle", "scout", "on", ("opportunities",), "#5CF5C8"),
    RoomSeed("vault", "Vault", "quartermaster", "on", ("money_tally",), "#F5D65C"),
    RoomSeed("gym", "Gym", "coach", "dimmed", ("setup",), "#F5733D"),
    RoomSeed("kitchen", "Kitchen", "cook", "dimmed", ("setup",), "#8CD64B"),
    RoomSeed("wardrobe", "Wardrobe", "stylist", "dimmed", ("setup",), "#D65CF5"),
    RoomSeed("quarters", "Quarters", "steward", "dimmed", ("setup",), "#F59B5C"),
    RoomSeed("rec", "Rec Room", "rec_officer", "dimmed", ("setup",), "#5C7CF5"),
    RoomSeed("observatory", "Observatory", "wellbeing_officer", "dimmed", ("setup",), "#7C5CF5"),
    RoomSeed("library", "Library", "librarian", "dimmed", ("setup",), "#5CB8F5"),
)
ROOM_KEYS = tuple(seed.key for seed in ROOMS)
STATES = ("on", "dimmed", "off")
TRACKS = ("day_job", "creative", "life")

# Decision D9: the existing crew's seats, confirmed by Marcus 2026-12-04.
CREW_SEATS = {
    "eleanor": {"seat": "project_lead", "home_room": "studio", "roams": False},
    "clara": {"seat": "comms_officer", "home_room": "comms", "roams": False},
    "maya": {"seat": "wellbeing_officer", "home_room": "observatory", "roams": True},
}


def seed(session: Session) -> dict:
    """Seat the existing crew and add any missing rooms. Never overwrites what is already there."""
    crew = list(session.exec(select(CrewMember)).all())
    seated = 0
    for member in crew:
        seat = CREW_SEATS.get(member.name.strip().lower())
        if seat and not member.seat:
            member.seat, member.home_room, member.roams = seat["seat"], seat["home_room"], seat["roams"]
            session.add(member)
            seated += 1
    by_seat = {member.seat: member.id for member in crew if member.seat}
    existing = {row.key for row in session.exec(select(Room)).all()}
    added = []
    for position, room in enumerate(ROOMS):
        if room.key in existing:
            continue
        session.add(Room(key=room.key, name=room.name, position=position, state=room.state, crew_seat=room.seat,
                         crew_member_id=by_seat.get(room.seat) if room.seat else None,
                         theme=json.dumps({"colour": room.colour, "art": "placeholder"}), modules=json.dumps(list(room.modules))))
        added.append(room.key)
    session.commit()
    return {"rooms_added": added, "crew_seated": seated}


# ---------------------------------------------------------------- placing records (data-model §4)

GOAL_ROOMS = {"career": "studio", "creative": "studio", "money": "vault", "income": "vault", "financial": "vault", "finance": "vault", "health": "gym",
              "family": "quarters", "wellbeing": "observatory"}
CALENDAR_TRACKS = {"day_job": "day_job", "project": "creative"}

# Every table carrying the shared fields, in the order the dry run reports them.
PLACED_TABLES = (Project, ProjectTask, Goal, Commitment, Nudge, Memory, Opportunity, Contact, Invoice, ReceivedIncome,
                 CalendarEvent, ProposedBlock)


class Placer:
    """Works out room and track for any placed record. Build once per request; it loads projects and calendar roles up front."""

    def __init__(self, session: Session):
        self.projects = {project.id: project for project in session.exec(select(Project)).all()}
        self._classifier: schedule.Classifier | None = None
        self._session = session

    def project(self, project: Project | None) -> tuple[str, str]:
        if project is None:
            return "bridge", "life"
        if project.room:
            return project.room, project.track
        return ("vault", "day_job") if project.is_day_job else ("studio", "creative")

    def _money_track(self, project_id: int | None) -> str:
        project = self.projects.get(project_id)
        return self.project(project)[1] if project else "creative"

    def calendar_track(self, calendar_name: str) -> str:
        if self._classifier is None:
            self._classifier = schedule.Classifier(self._session)
        return CALENDAR_TRACKS.get(self._classifier.role_of(calendar_name), "life")

    def derive(self, row) -> tuple[str, str]:
        """The rule-based room and track, ignoring whatever the record holds now."""
        if isinstance(row, Project):
            return ("vault", "day_job") if row.is_day_job else ("studio", "creative")
        if isinstance(row, ProjectTask):
            return self.project(self.projects.get(row.project_id))
        if isinstance(row, Opportunity):
            return "shuttle", "creative"
        if isinstance(row, CalendarEvent):
            return "navigation", self.calendar_track(row.calendar_name)
        if isinstance(row, (Invoice, ReceivedIncome)):
            return "vault", self._money_track(row.project_id)
        if isinstance(row, Goal):
            return GOAL_ROOMS.get((row.area or "").strip().lower(), "bridge"), "life"
        return "bridge", "life"

    def place(self, row) -> tuple[str, str]:
        """Where a record lives: its own room if set, otherwise the rules."""
        return (row.room, row.track) if row.room else self.derive(row)


def backfill(session: Session, dry_run: bool = True) -> dict:
    """Fill room and track for records whose room is still empty. A dry run writes nothing and only counts."""
    placer = Placer(session)
    report = {}
    for model in PLACED_TABLES:
        rows = list(session.exec(select(model)).all())
        counts: Counter = Counter()
        already = 0
        for row in rows:
            if row.room:
                already += 1
                continue
            room, track = placer.derive(row)
            counts[(room, track)] += 1
            if not dry_run:
                row.room, row.track = room, track
                session.add(row)
                if isinstance(row, Project):
                    placer.projects[row.id] = row  # its missions copy what it just got
        report[model.__tablename__] = {"total": len(rows), "already_placed": already, "to_place": sum(counts.values()),
                                       "by_room_track": {f"{room}/{track}": n for (room, track), n in sorted(counts.items())}}
    if dry_run:
        session.rollback()
    else:
        session.commit()
    return report


def format_report(report: dict, dry_run: bool) -> str:
    lines = ["DRY RUN: nothing written." if dry_run else "Applied."]
    for table, row in report.items():
        lines.append(f"{table}: {row['total']} rows, {row['to_place']} to place, {row['already_placed']} already placed")
        for key, n in row["by_room_track"].items():
            lines.append(f"    {key}: {n}")
    return "\n".join(lines)
