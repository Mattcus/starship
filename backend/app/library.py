"""The Library (Phase 5, slice H): skills, level checklists, practice time and the learning list.

- Skills: any he likes, levels 1–10. A skill's level is worked out by plain rules from its checklist: the highest level
  where every step of that level and every level below it is ticked. Ticking is his; the app never guesses.
- Checklists: when he asks, Iris writes a short, concrete checklist for each level in one model call (Claude when it's
  chosen and inside the caps, else the local model). It arrives as an approval card in his chat with Iris; nothing
  changes until he approves it. He can also write and edit steps himself.
- Practice: logged by hand, plus any confirmed block tagged with the skill (`skill-<id>`), from a practice suggestion
  or a Studio work block. "Find a time" (and a quiet daily rule for skills behind their weekly goal) offers one ghost
  block in a free slot; he confirms, moves or skips it in Navigation.
- The learning list: courses, books, tutorials and videos, for a skill or on their own, with how far through.
"""
from __future__ import annotations

import json
import logging
from contextlib import contextmanager
from datetime import date, datetime, time, timedelta, timezone

from sqlmodel import Session, select

from . import day_context
from .models import ChatMessage, CrewMember, LearnItem, PracticeLog, ProposedBlock, Room, Skill, SkillLevel

log = logging.getLogger(__name__)

ROOM = "library"
LEVELS = 10
STEPS_PER_LEVEL = 5
LEARN_KINDS = {"course": "Course", "book": "Book", "tutorial": "Tutorial", "video": "Video"}
LEARN_STATUSES = ("want", "doing", "done")
PRACTICE_MINUTES = 30
PRACTICE_LOOKAHEAD = 7
TOOL = "propose_skill_levels"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _today(session: Session, now: datetime | None = None) -> date:
    return (now or _now()).astimezone(day_context.zone_for(session)).date()


def _words(value, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit]


def _int(value, low: int, high: int) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return max(low, min(high, number))


def _date(value) -> date | None:
    try:
        return value if isinstance(value, date) else date.fromisoformat(str(value)[:10]) if value else None
    except ValueError:
        return None


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def seed(session: Session) -> bool:
    """Open the Library the first time, like the Gym, the Quarters and the Rec Room (D17). A room he switched off stays off."""
    room = session.get(Room, ROOM)
    if room is None or room.setup_status != "not_started" or json.loads(room.modules or "[]") != ["setup"]:
        return False
    room.modules, room.setup_status, room.updated_at = json.dumps(["library"]), "done", _now()
    if room.state == "dimmed":
        room.state = "on"
    session.add(room)
    session.commit()
    return True


def _find(session: Session, model, key) -> object | None:
    key = str(key or "")
    row = session.get(model, int(key)) if key.isdigit() else None
    return row or (session.exec(select(model).where(model.client_id == key)).first() if key else None)


def _by_body(session: Session, model, data: dict):
    row = session.get(model, int(data["id"])) if data.get("id") else None
    if row is None and data.get("client_id"):
        row = session.exec(select(model).where(model.client_id == data["client_id"])).first()
    return row


# ---------------------------------------------------------------- skills and their checklists

def skills(session: Session) -> list[Skill]:
    return list(session.exec(select(Skill).where(Skill.archived.is_(False)).order_by(Skill.sort, Skill.id)).all())


def find_skill(session: Session, key) -> Skill | None:
    row = _find(session, Skill, key)
    return row if row is not None and not row.archived else None


def steps(session: Session, skill_id: int) -> list[SkillLevel]:
    return list(session.exec(select(SkillLevel).where(SkillLevel.skill_id == skill_id, SkillLevel.archived.is_(False))
                             .order_by(SkillLevel.level, SkillLevel.sort, SkillLevel.id)).all())


def level_of(rows: list[SkillLevel]) -> int:
    """The highest level where every step of it and of every level below it is ticked. A level with no steps stops it."""
    level = 0
    for number in range(1, LEVELS + 1):
        found = [row for row in rows if row.level == number]
        if not found or not all(row.done for row in found):
            break
        level = number
    return level


def _relevel(session: Session, skill: Skill, now: datetime) -> None:
    skill.level, skill.updated_at = level_of(steps(session, skill.id)), now
    session.add(skill)


def save_skill(session: Session, data: dict, now: datetime | None = None) -> Skill:
    """His own add or edit. The phone sends the whole record."""
    now = now or _now()
    row = _by_body(session, Skill, data)
    if row is None:
        row = Skill(client_id=_words(data.get("client_id"), 120), room=ROOM, created_at=now,
                    sort=max((skill.sort for skill in skills(session)), default=-1) + 1)
    title = _words(data.get("title"), 120)
    if not title and not row.title:
        raise ValueError("Name the skill")
    row.title = title or row.title
    for name, limit in (("area", 60), ("why", 300)):
        if name in data:
            setattr(row, name, _words(data[name], limit))
    if "notes" in data:
        row.notes = str(data["notes"] or "")[:1000].strip()
    if "minutes_week" in data:
        row.minutes_week = _int(data["minutes_week"], 0, 3000) or 0
    row.archived, row.updated_at = False, now
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def remove_skill(session: Session, row: Skill, now: datetime | None = None) -> None:
    """Archive it. Its waiting practice blocks go; confirmed ones are his."""
    now = now or _now()
    row.archived, row.updated_at = True, now
    session.add(row)
    for block in _blocks(session, row.id, statuses=("proposed",)):
        block.status, block.updated_at = "rejected", now
        session.add(block)
    session.commit()


def save_step(session: Session, data: dict, now: datetime | None = None) -> SkillLevel:
    """His own step: which skill, which level, what."""
    now = now or _now()
    row = _by_body(session, SkillLevel, data)
    if row is None:
        skill = find_skill(session, data.get("skill"))
        if skill is None:
            raise LookupError("No such skill")
        level = _int(data.get("level"), 1, LEVELS) or 1
        row = SkillLevel(client_id=_words(data.get("client_id"), 120), skill_id=skill.id, room=ROOM, created_at=now,
                         sort=max((step.sort for step in steps(session, skill.id) if step.level == level), default=-1) + 1)
    title = _words(data.get("title"), 200)
    if not title and not row.title:
        raise ValueError("Say what you can do at this level")
    row.title = title or row.title
    if "level" in data:
        row.level = _int(data["level"], 1, LEVELS) or row.level
    if "done" in data:
        _tick(row, bool(data["done"]), _today(session, now))
    row.archived, row.updated_at = False, now
    session.add(row)
    skill = session.get(Skill, row.skill_id)
    session.flush()
    _relevel(session, skill, now)
    session.commit()
    session.refresh(row)
    return row


def _tick(row: SkillLevel, done: bool, today: date) -> None:
    row.done = done
    row.done_on = (row.done_on or today) if done else None


def tick_step(session: Session, row: SkillLevel, done: bool, now: datetime | None = None) -> Skill:
    """Sends the state, so a retry from the offline queue can't flip it back."""
    now = now or _now()
    _tick(row, done, _today(session, now))
    row.updated_at = now
    session.add(row)
    session.flush()
    skill = session.get(Skill, row.skill_id)
    _relevel(session, skill, now)
    session.commit()
    session.refresh(skill)
    return skill


def remove_step(session: Session, row: SkillLevel, now: datetime | None = None) -> None:
    now = now or _now()
    row.archived, row.updated_at = True, now
    session.add(row)
    session.flush()
    _relevel(session, session.get(Skill, row.skill_id), now)
    session.commit()


# ---------------------------------------------------------------- Iris writes the checklist (one call, an approval card)

def librarian(session: Session) -> CrewMember | None:
    crew = session.exec(select(CrewMember).where(CrewMember.active.is_(True), CrewMember.seat == "librarian")).first()
    return crew or session.exec(select(CrewMember).where(CrewMember.active.is_(True), CrewMember.name == "Iris")).first()


SCHEMA = [{"type": "function", "function": {
    "name": TOOL,
    "description": "Librarian: propose a checklist for each level (1 to 10) of one of Marcus's skills. Nothing changes until he approves the card.",
    "parameters": {"type": "object", "properties": {
        "skill_id": {"type": "integer"},
        "why": {"type": "string", "description": "One short sentence he will see, to him (you, not he): how the levels build."},
        "levels": {"type": "array", "minItems": LEVELS, "maxItems": LEVELS, "items": {"type": "object", "properties": {
            "level": {"type": "integer", "minimum": 1, "maximum": LEVELS},
            "steps": {"type": "array", "minItems": 1, "maxItems": STEPS_PER_LEVEL, "items": {"type": "string"},
                      "description": "2 to 4 short, concrete things he can do or show at this level, each one he can tick."}},
            "required": ["level", "steps"], "additionalProperties": False}},
    }, "required": ["skill_id", "levels"], "additionalProperties": False},
}}]


def _prompt(skill: Skill, member: CrewMember) -> str:
    about = "; ".join(bit for bit in (f"area: {skill.area}" if skill.area else "", f"why he's learning it: {skill.why}" if skill.why else "") if bit)
    return (f"You are {member.name}, the ship's Librarian: patient, curious and encouraging. Marcus is learning "
            f"“{skill.title}”{f' ({about})' if about else ''}. Write a checklist for each level from 1 (a complete beginner's "
            f"first wins) to 10 (mastery). Each level has 2 to 4 short, concrete steps he can do or show and tick off himself "
            f"(\"Play C, F and G chords cleanly\", not \"Understand chords\"). Each level builds on the one before. Plain, "
            f"everyday words, no jargon, nothing longer than one line. Call {TOOL} with skill_id {skill.id}.")


def clean_levels(args: dict) -> dict[int, list[str]]:
    levels: dict[int, list[str]] = {}
    for entry in args.get("levels") or []:
        if not isinstance(entry, dict):
            continue
        number = _int(entry.get("level"), 1, LEVELS)
        found = [_words(step, 200).rstrip(".") for step in entry.get("steps") or [] if _words(step, 200).rstrip(".")]
        if number and found:
            levels.setdefault(number, [])
            levels[number] = (levels[number] + found)[:STEPS_PER_LEVEL]
    return dict(sorted(levels.items()))


def build_levels(session: Session, args: dict) -> dict:
    """The approval card for a checklist: the whole list, so he sees what he's approving."""
    skill = find_skill(session, args.get("skill_id"))
    if skill is None:
        return {"error": "That skill isn't in the Library."}
    levels = clean_levels(args)
    if len(levels) < 3:
        return {"error": "Write steps for every level, 1 to 10."}
    lines = [f"Library: a checklist for {skill.title}, levels {min(levels)} to {max(levels)}"]
    if args.get("why"):
        lines.append(_words(args["why"], 300))
    lines += [f"Level {number}: " + "; ".join(found) for number, found in levels.items()]
    payload = {"skill_id": skill.id, "levels": {str(number): found for number, found in levels.items()},
               "written_by": _words(args.get("created_by"), 80) or "Iris"}
    return {"summary": "\n".join(lines), "action": {"tool": TOOL, "arguments": payload}}


def apply_levels(session: Session, args: dict) -> None:
    """Approved: the new steps go in. His own steps and anything ticked stay; Iris's earlier unticked steps are replaced."""
    skill = find_skill(session, args.get("skill_id"))
    if skill is None:
        raise ValueError("That skill has been removed.")
    now = _now()
    writer = f"crew:{args.get('written_by') or 'Iris'}"
    existing = steps(session, skill.id)
    for row in existing:
        if row.source.startswith("crew:") and not row.done:
            row.archived, row.updated_at = True, now
            session.add(row)
    kept = {(row.level, row.title.casefold()) for row in existing if not (row.source.startswith("crew:") and not row.done)}
    for number, found in (args.get("levels") or {}).items():
        for index, title in enumerate(found):
            if (int(number), title.casefold()) in kept:
                continue
            session.add(SkillLevel(skill_id=skill.id, level=int(number), title=title, sort=100 + index, room=ROOM,
                                   source=writer, created_at=now, updated_at=now))
    session.flush()
    _relevel(session, skill, now)
    session.commit()


@contextmanager
def _open_session():
    from .db import engine
    with Session(engine) as session:
        yield session


async def write_checklist(skill_id: int) -> int | None:
    """Ask Iris for the checklist (run in the background, so the phone never waits). Returns the card's id."""
    from . import approvals, chat_model, crew_chat
    with _open_session() as session:
        skill, member = session.get(Skill, skill_id), librarian(session)
        if skill is None or skill.archived or member is None:
            return None
        try:
            completion = await chat_model.complete(session, member, [{"role": "system", "content": _prompt(skill, member)},
                                                                     {"role": "user", "content": f"Write the levels for {skill.title}."}],
                                                   tool_schemas=SCHEMA, force_tool=TOOL, max_output=1800)
        except Exception as exc:
            log.info("Iris couldn't write the checklist (%s)", type(exc).__name__)
            return None
        call = next((call for call in completion.tool_calls if call["name"] == TOOL), None)
        args = (call or {}).get("arguments") or {}
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except ValueError:
                args = {}
        args = {**args, "skill_id": skill.id, "created_by": member.name}
        proposal = approvals.build_proposal(session, TOOL, args)
        thread = crew_chat.thread_for_member(session, member)
        if "error" in proposal:
            session.add(ChatMessage(thread_id=thread.id or 0, role="assistant", provider=completion.provider, model_name=completion.model,
                                    content=f"I tried to write the levels for {skill.title} but couldn't get it right. Ask me again in the Library."))
            session.commit()
            return None
        card = ChatMessage(thread_id=thread.id or 0, role="assistant", content=proposal["summary"], provider=completion.provider,
                           model_name=completion.model, approval_action=json.dumps(proposal["action"], ensure_ascii=False),
                           approval_status="pending")
        session.add(card)
        session.commit()
        session.refresh(card)
        skill.card_id, skill.updated_at = card.id, _now()
        session.add(skill)
        session.commit()
        return card.id


def checklist_state(session: Session, skill: Skill, rows: list[SkillLevel]) -> str:
    card = session.get(ChatMessage, skill.card_id) if skill.card_id else None
    if card is not None and card.approval_status == "pending":
        return "waiting"
    return "set" if rows else "none"


# ---------------------------------------------------------------- practice

def _week_start(today: date) -> date:
    return today - timedelta(days=today.weekday())


def _blocks(session: Session, skill_id: int, statuses=("proposed", "approved")) -> list[ProposedBlock]:
    tag = f"skill-{skill_id}"
    rows = session.exec(select(ProposedBlock).where(ProposedBlock.tags.contains(tag), ProposedBlock.status.in_(statuses))).all()
    return [row for row in rows if tag in row.tags.replace(",", " ").split()]


def log_practice(session: Session, data: dict, now: datetime | None = None) -> PracticeLog:
    """Safe to repeat: matched on the phone's client id."""
    now = now or _now()
    row = _by_body(session, PracticeLog, data)
    if row is None:
        skill = find_skill(session, data.get("skill"))
        if skill is None:
            raise LookupError("No such skill")
        row = PracticeLog(client_id=_words(data.get("client_id"), 120), skill_id=skill.id, on=_today(session, now), room=ROOM, created_at=now)
    row.on = _date(data.get("on")) or row.on
    row.minutes = _int(data.get("minutes"), 1, 600) or row.minutes
    if "note" in data:
        row.note = _words(data["note"], 300)
    row.archived, row.updated_at = False, now
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def remove_practice(session: Session, row: PracticeLog, now: datetime | None = None) -> None:
    row.archived, row.updated_at = True, now or _now()
    session.add(row)
    session.commit()


def practice(session: Session, skill: Skill, today: date, now: datetime) -> dict:
    """This week's minutes (Monday on), from his logs and confirmed blocks that have finished; and the recent entries."""
    zone = day_context.zone_for(session)
    start = _week_start(today)
    logs = list(session.exec(select(PracticeLog).where(PracticeLog.skill_id == skill.id, PracticeLog.archived.is_(False))
                             .order_by(PracticeLog.on.desc(), PracticeLog.id.desc())).all())
    week = sum(row.minutes for row in logs if row.on >= start)
    entries = [{"id": row.id, "client_id": row.client_id, "on": row.on.isoformat(), "minutes": row.minutes, "note": row.note,
                "from": "log"} for row in logs[:6]]
    for block in _blocks(session, skill.id, statuses=("approved",)):
        end = _aware(block.end_at)
        if end > now:
            continue
        minutes = int((end - _aware(block.start_at)).total_seconds() // 60)
        on = end.astimezone(zone).date()
        if on >= start:
            week += minutes
        entries.append({"id": None, "client_id": "", "on": on.isoformat(), "minutes": minutes, "note": block.title, "from": "block"})
    entries.sort(key=lambda entry: entry["on"], reverse=True)
    total = sum(row.minutes for row in logs) + sum(int((_aware(b.end_at) - _aware(b.start_at)).total_seconds() // 60)
                                                  for b in _blocks(session, skill.id, statuses=("approved",)) if _aware(b.end_at) <= now)
    return {"week": week, "total": total, "recent": entries[:6]}


def upcoming_block(session: Session, skill: Skill, now: datetime) -> ProposedBlock | None:
    rows = [row for row in _blocks(session, skill.id) if _aware(row.end_at) > now]
    return min(rows, key=lambda row: row.start_at) if rows else None


def offer_practice(session: Session, skill: Skill, now: datetime | None = None, minutes: int | None = None) -> ProposedBlock | None:
    """One ghost block in the first free slot in the next week. Never two waiting for the same skill."""
    from . import schedule
    now = now or _now()
    existing = upcoming_block(session, skill, now)
    if existing is not None:
        return existing
    today = _today(session, now)
    length = timedelta(minutes=minutes or PRACTICE_MINUTES)
    member = librarian(session)
    availability = schedule.Availability(session, now, today + timedelta(days=PRACTICE_LOOKAHEAD))
    for offset in range(PRACTICE_LOOKAHEAD):
        for start, end in availability.free_windows(today + timedelta(days=offset)):
            if end - start < length:
                continue
            done = practice(session, skill, today, now)["week"]
            reason = (f"{done} of {skill.minutes_week} min this week" if skill.minutes_week else "A little practice") + \
                      (f". You're at level {skill.level}." if skill.level else ".")
            block = ProposedBlock(title=f"Practise {skill.title}", start_at=start.astimezone(timezone.utc),
                                  end_at=(start + length).astimezone(timezone.utc), reason=reason,
                                  created_by=member.name if member else "Library", room=ROOM, track="life",
                                  tags=f"skill-{skill.id}", source="rule:practice")
            session.add(block)
            session.commit()
            session.refresh(block)
            return block
    return None


def practice_job_run(session: Session, now: datetime | None = None) -> ProposedBlock | None:
    """The quiet daily rule: the one skill furthest behind its weekly goal (pro rata for the day of the week) gets a
    practice block, if it hasn't one waiting. At most one a day; ghost blocks never notify."""
    now = now or _now()
    today = _today(session, now)
    since = datetime.combine(today, time.min, day_context.zone_for(session)).astimezone(timezone.utc)
    if session.exec(select(ProposedBlock).where(ProposedBlock.source == "rule:practice", ProposedBlock.created_at >= since)).first():
        return None
    behind = []
    for skill in skills(session):
        if not skill.minutes_week or upcoming_block(session, skill, now) is not None:
            continue
        due = skill.minutes_week * (today.weekday() + 1) / 7
        done = practice(session, skill, today, now)["week"]
        if done < due:
            behind.append((done / skill.minutes_week, skill.sort, skill))
    if not behind:
        return None
    return offer_practice(session, min(behind, key=lambda entry: entry[:2])[2], now)


async def practice_job() -> None:
    """Once a day (scheduler)."""
    with _open_session() as session:
        practice_job_run(session)


# ---------------------------------------------------------------- the learning list

def learning(session: Session) -> list[LearnItem]:
    return list(session.exec(select(LearnItem).where(LearnItem.archived.is_(False)).order_by(LearnItem.sort, LearnItem.id)).all())


def save_learn(session: Session, data: dict, now: datetime | None = None) -> LearnItem:
    now = now or _now()
    row = _by_body(session, LearnItem, data)
    if row is None:
        row = LearnItem(client_id=_words(data.get("client_id"), 120), room=ROOM, created_at=now,
                        sort=max((item.sort for item in learning(session)), default=-1) + 1)
    title = _words(data.get("title"), 200)
    if not title and not row.title:
        raise ValueError("Say what it is")
    row.title = title or row.title
    if data.get("kind") in LEARN_KINDS:
        row.kind = data["kind"]
    if "skill" in data:
        skill = find_skill(session, data["skill"]) if data["skill"] not in (None, "") else None
        row.skill_id = skill.id if skill else None
    if "link" in data:
        row.link = str(data["link"] or "").strip()[:500]
    if "percent" in data:
        row.percent = _int(data["percent"], 0, 100)
    if data.get("status") in LEARN_STATUSES:
        row.status = data["status"]
        if row.status == "done":
            row.percent = 100
    if "notes" in data:
        row.notes = str(data["notes"] or "")[:1000].strip()
    row.archived, row.updated_at = False, now
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def remove_learn(session: Session, row: LearnItem, now: datetime | None = None) -> None:
    row.archived, row.updated_at = True, now or _now()
    session.add(row)
    session.commit()


def learn_json(row: LearnItem) -> dict:
    return {"id": row.id, "client_id": row.client_id, "skill_id": row.skill_id, "kind": row.kind, "title": row.title,
            "link": row.link, "status": row.status, "percent": row.percent, "notes": row.notes}


# ---------------------------------------------------------------- the screen, the carousel and chat

def step_json(row: SkillLevel) -> dict:
    return {"id": row.id, "client_id": row.client_id, "skill_id": row.skill_id, "level": row.level, "title": row.title,
            "done": row.done, "done_on": row.done_on.isoformat() if row.done_on else None, "by": row.source.removeprefix("crew:") if row.source.startswith("crew:") else ""}


def skill_json(session: Session, skill: Skill, today: date, now: datetime) -> dict:
    rows = steps(session, skill.id)
    levels = []
    for number in range(1, LEVELS + 1):
        found = [row for row in rows if row.level == number]
        if found:
            levels.append({"level": number, "done": all(row.done for row in found), "steps": [step_json(row) for row in found]})
    block = upcoming_block(session, skill, now)
    worked = practice(session, skill, today, now)
    next_level = next((entry for entry in levels if entry["level"] == skill.level + 1), None)
    return {"id": skill.id, "client_id": skill.client_id, "title": skill.title, "area": skill.area, "why": skill.why,
            "notes": skill.notes, "level": skill.level, "minutes_week": skill.minutes_week, "checklist": checklist_state(session, skill, rows),
            "levels": levels, "next": next_level, "practice": worked,
            "block": {"id": block.id, "start_at": _aware(block.start_at).isoformat(), "end_at": _aware(block.end_at).isoformat(),
                      "status": block.status} if block else None}


def screen(session: Session, now: datetime | None = None) -> dict:
    now = now or _now()
    today = _today(session, now)
    member = librarian(session)
    return {"date": today.isoformat(), "skills": [skill_json(session, skill, today, now) for skill in skills(session)],
            "learning": [learn_json(row) for row in learning(session)],
            "kinds": [{"key": key, "label": label} for key, label in LEARN_KINDS.items()],
            "librarian": {"id": member.id, "name": member.name} if member else None, "generated_at": now.isoformat()}


def glance(session: Session) -> dict:
    rows = skills(session)
    if not rows:
        return {"line": "No skills yet", "detail": "Add a skill and Iris will map out the levels", "badge": 0, "highlights": []}
    now, today = _now(), _today(session)
    top = max(rows, key=lambda row: (row.level, -row.sort))
    week = sum(practice(session, row, today, now)["week"] for row in rows)
    return {"line": f"{top.title}: level {top.level}" if top.level else f"{len(rows)} skill{'s' if len(rows) != 1 else ''} on the go",
            "detail": f"{week} min practice this week", "badge": 0,
            "highlights": [{"label": f"Level {row.level}" if row.level else "Starting out", "value": row.title, "symbol": "graduationcap.fill",
                            "progress": row.level / LEVELS, "cents": None} for row in rows[:3]]}


def chat_context(session: Session) -> str:
    now, today = _now(), _today(session)
    lines = []
    for skill in skills(session)[:8]:
        rows = steps(session, skill.id)
        upcoming = [row.title for row in rows if row.level == skill.level + 1 and not row.done]
        week = practice(session, skill, today, now)["week"]
        lines.append(f"{skill.title} (level {skill.level}/10, {week} of {skill.minutes_week} min this week"
                     + (f"; next: {', '.join(upcoming[:3])}" if upcoming else "; no checklist yet" if not rows else "") + ")")
    doing = [row.title for row in learning(session) if row.status == "doing"][:6]
    return ("Library. Skills: " + ("; ".join(lines) or "none yet") + ". Learning now: " + (", ".join(doing) or "nothing")
            + ". To write a skill's level checklist, Marcus taps 'Ask Iris' on it in the Library.")
