"""Goal rewards across every room (Phase 5, slice I).

Plain rules award trophies and badges for finished quests, achieved goals, streaks, skill levels and milestones. Each
is awarded once (its `key`), keeps the day it was earned and what it was for, and stays even if the thing is undone.
Every trophy or badge unlocks the next piece in a fixed list: a decoration for a room or a crew look part. Real treats
are his own, optional and off by default; the Vault only says whether one fits. No AI, nothing bought for him.
"""
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from sqlmodel import Session, select

from . import crew_life, path, quests, vault
from .models import (Goal, Habit, Project, RecItem, RewardSettings, Room, Routine, Skill, Treat, Trophy, Unlock,
                     Workout)

TIERS = ("bronze", "silver", "gold")
STREAKS = ((7, "bronze"), (30, "silver"), (100, "gold"))
SKILL_LEVELS = ((5, "silver"), (10, "gold"))
WORKOUTS = ((10, "bronze"), (50, "silver"), (100, "gold"), (250, "gold"))
REC_FINISHED = ((10, "bronze"), (50, "silver"))
FREEDOM = {25: "bronze", 50: "silver", 75: "silver", 100: "gold"}

# What trophies unlock, in order: decorations and crew looks take turns. New pieces only ever go on the end.
CATALOGUE = (
    {"key": "decor:plant", "kind": "decor", "label": "Potted plant"},
    {"key": "avatar:headwear:captain", "kind": "avatar", "part": "headwear", "option": "captain", "label": "Captain's hat"},
    {"key": "decor:lamp", "kind": "decor", "label": "Floor lamp"},
    {"key": "avatar:collarColor:silver", "kind": "avatar", "part": "collarColor", "option": "silver", "label": "Silver top"},
    {"key": "decor:rug", "kind": "decor", "label": "Round rug"},
    {"key": "avatar:eyewear:stars", "kind": "avatar", "part": "eyewear", "option": "stars", "label": "Star shades"},
    {"key": "decor:trophy", "kind": "decor", "label": "Trophy stand"},
    {"key": "avatar:background:gold", "kind": "avatar", "part": "background", "option": "gold", "label": "Gold background"},
    {"key": "decor:globe", "kind": "decor", "label": "Globe"},
    {"key": "avatar:headwear:crown", "kind": "avatar", "part": "headwear", "option": "crown", "label": "Crown"},
    {"key": "decor:beanbag", "kind": "decor", "label": "Beanbag"},
    {"key": "avatar:collar:jacket", "kind": "avatar", "part": "collar", "option": "jacket", "label": "Flight jacket"},
    {"key": "decor:tank", "kind": "decor", "label": "Fish tank"},
    {"key": "avatar:hairColor:silver", "kind": "avatar", "part": "hairColor", "option": "silver", "label": "Silver hair"},
    {"key": "decor:neon", "kind": "decor", "label": "Neon sign"},
    {"key": "avatar:headwear:helmet", "kind": "avatar", "part": "headwear", "option": "helmet", "label": "Space helmet"},
)
DECOR_PER_ROOM = 2
ZONE = ZoneInfo("Australia/Melbourne")
TREAT_FOR = {"quest": "A quest", "goal": "A goal", "other": "Something else"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _day(moment: datetime | None, today: date) -> date:
    """The Melbourne day a record changed, never after today (old rows may have no time zone; they're UTC)."""
    if moment is None:
        return today
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return min(today, moment.astimezone(ZONE).date())


def _plural(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


# ---------------------------------------------------------------- what's been earned, by plain rules

def candidates(session: Session, today: date) -> list[dict]:
    """Every trophy and badge the records say he's earned, whether or not it's been awarded yet."""
    found: list[dict] = []
    holders = {row.id for row in session.exec(select(Project)).all() if vault.HOLDER_TAG in (row.tags or "").split(",")}
    for quest in session.exec(select(Project).where(Project.status == "done")).all():
        if quest.id in holders or quest.is_day_job:
            continue
        main = quest.quest_type == "main"
        found.append({"key": f"quest:{quest.id}", "kind": "trophy", "tier": "gold" if main else "silver", "room": quest.room or "studio",
                      "title": quest.title, "detail": f"Finished the {'main' if main else 'side'} quest",
                      "earned_on": _day(quest.updated_at, today)})
    for goal in session.exec(select(Goal).where(Goal.status == "achieved")).all():
        found.append({"key": f"goal:{goal.id}", "kind": "trophy", "tier": "gold", "room": goal.room or "bridge",
                      "title": goal.title, "detail": "Goal achieved", "earned_on": _day(goal.updated_at, today)})
    for model, word in ((Habit, "habit"), (Routine, "routine")):
        for row in session.exec(select(model)).all():
            for days, tier in STREAKS:
                if (row.best_streak or 0) >= days:
                    found.append({"key": f"{word}:{row.id}:{days}", "kind": "badge", "tier": tier, "room": row.room or "bridge",
                                  "title": f"{days} in a row", "detail": f"{row.title}, {days} times in a row", "earned_on": today})
    for skill in session.exec(select(Skill).where(Skill.archived.is_(False))).all():
        for level, tier in SKILL_LEVELS:
            if skill.level >= level:
                found.append({"key": f"skill:{skill.id}:{level}", "kind": "trophy", "tier": tier, "room": "library",
                              "title": f"{skill.title}: level {level}", "detail": f"Reached level {level} on the checklist",
                              "earned_on": today})
    done = sorted(row.day for row in session.exec(select(Workout).where(Workout.status == "done", Workout.archived.is_(False))).all())
    for count, tier in WORKOUTS:
        if len(done) >= count:
            found.append({"key": f"workouts:{count}", "kind": "badge", "tier": tier, "room": "gym", "title": f"{count} workouts",
                          "detail": f"{count} workouts logged", "earned_on": done[count - 1]})
    finished = sorted(row.finished_on or today for row in session.exec(select(RecItem).where(RecItem.status == "done", RecItem.archived.is_(False))).all())
    for count, tier in REC_FINISHED:
        if len(finished) >= count:
            found.append({"key": f"rec:{count}", "kind": "badge", "tier": tier, "room": "rec", "title": f"{count} finished",
                          "detail": f"{count} shows, films, games, books or podcasts finished", "earned_on": finished[count - 1]})
    try:
        from . import paid_work
        hits = paid_work._hits(session.get(paid_work.FinancialProfile, 1))
    except Exception:  # the freedom tracker is optional; trophies still work without it
        hits = {}
    for mark, tier in FREEDOM.items():
        if str(mark) in hits:
            found.append({"key": f"freedom:{mark}", "kind": "trophy", "tier": tier, "room": "vault", "title": f"{mark}% of the way",
                          "detail": f"Outside income reached {mark}% of the freedom target",
                          "earned_on": date.fromisoformat(hits[str(mark)])})
    return found


def _next_unlock(session: Session) -> dict | None:
    have = {row.key for row in session.exec(select(Unlock)).all()}
    return next((item for item in CATALOGUE if item["key"] not in have), None)


def check(session: Session, today: date | None = None) -> list[Trophy]:
    """Award anything new, each with the next unlock, and mark treats whose quest or goal is done. Safe to run often."""
    today = today or crew_life.local_today(session)
    have = {row.key for row in session.exec(select(Trophy)).all()}
    new = sorted((item for item in candidates(session, today) if item["key"] not in have), key=lambda item: (item["earned_on"], item["key"]))
    awarded = []
    for item in new:
        trophy = Trophy(**item)
        session.add(trophy)
        session.flush()
        piece = _next_unlock(session)
        if piece:
            session.add(Unlock(key=piece["key"], kind=piece["kind"], part=piece.get("part", ""), option=piece.get("option", ""),
                               label=piece["label"], trophy_id=trophy.id, earned_on=item["earned_on"]))
            trophy.unlock_key = piece["key"]
            session.flush()
        awarded.append(trophy)
    changed = _earn_treats(session, today)
    if awarded or changed:
        session.commit()
    return awarded


# ---------------------------------------------------------------- decorations

def place(session: Session, key: str, room_key: str) -> Unlock:
    """Marcus's own tap: put a decoration in a room ("" puts it away). A room holds two."""
    row = session.exec(select(Unlock).where(Unlock.key == key, Unlock.kind == "decor")).first()
    if row is None:
        raise LookupError("That decoration isn't unlocked yet.")
    if room_key:
        if session.get(Room, room_key) is None:
            raise ValueError("Pick a room.")
        others = [other for other in session.exec(select(Unlock).where(Unlock.kind == "decor", Unlock.room == room_key)).all() if other.id != row.id]
        if len(others) >= DECOR_PER_ROOM:
            raise ValueError(f"That room already has {DECOR_PER_ROOM} pieces. Put one away first.")
    row.room, row.updated_at = room_key, _now()
    session.add(row)
    session.commit()
    return row


def decor_by_room(session: Session) -> dict[str, list[dict]]:
    """For the carousel: which pieces stand in which room, each in its own spot (0 or 1)."""
    rooms: dict[str, list[dict]] = {}
    for row in session.exec(select(Unlock).where(Unlock.kind == "decor", Unlock.room != "").order_by(Unlock.updated_at, Unlock.id)).all():
        pieces = rooms.setdefault(row.room, [])
        pieces.append({"key": row.key.removeprefix("decor:"), "spot": len(pieces)})
    return rooms


def avatar_options(session: Session) -> list[str]:
    """Crew look parts he's unlocked, as "part:option"."""
    return [f"{row.part}:{row.option}" for row in session.exec(select(Unlock).where(Unlock.kind == "avatar")).all()]


# ---------------------------------------------------------------- real treats (optional, off by default)

def settings(session: Session) -> RewardSettings:
    return session.get(RewardSettings, 1) or RewardSettings(id=1)


def set_treats(session: Session, on: bool) -> RewardSettings:
    row = settings(session)
    row.treats_on, row.updated_at = bool(on), _now()
    session.add(row)
    session.commit()
    return row


def _target_done(session: Session, row: Treat) -> bool:
    if row.for_kind == "quest" and row.for_id:
        quest = session.get(Project, row.for_id)
        return bool(quest and quest.status == "done")
    if row.for_kind == "goal" and row.for_id:
        goal = session.get(Goal, row.for_id)
        return bool(goal and goal.status == "achieved")
    return False


def _earn_treats(session: Session, today: date) -> bool:
    changed = False
    for row in session.exec(select(Treat).where(Treat.status == "waiting", Treat.archived.is_(False))).all():
        if _target_done(session, row):
            row.status, row.earned_on, row.updated_at = "earned", today, _now()
            session.add(row)
            changed = True
    return changed


def _find_treat(session: Session, data: dict) -> Treat | None:
    row = session.get(Treat, int(data["id"])) if data.get("id") else None
    if row is None and data.get("client_id"):
        row = session.exec(select(Treat).where(Treat.client_id == data["client_id"])).first()
    return row


def find_treat(session: Session, key) -> Treat | None:
    key = str(key or "")
    row = session.get(Treat, int(key)) if key.isdigit() else None
    row = row or (session.exec(select(Treat).where(Treat.client_id == key)).first() if key else None)
    return row if row is not None and not row.archived else None


def save_treat(session: Session, data: dict) -> Treat:
    title = str(data.get("title") or "").strip()[:120]
    if not title:
        raise ValueError("Give the treat a name.")
    for_kind = data.get("for_kind") if data.get("for_kind") in TREAT_FOR else "other"
    for_id = data.get("for_id") if for_kind != "other" else None
    for_title = str(data.get("for_title") or "").strip()[:160]
    if for_kind == "quest":
        quest = session.get(Project, for_id) if for_id else None
        if quest is None:
            raise ValueError("Pick the quest it's for.")
        for_title = quest.title
    elif for_kind == "goal":
        goal = session.get(Goal, for_id) if for_id else None
        if goal is None:
            raise ValueError("Pick the goal it's for.")
        for_title = goal.title
    elif not for_title:
        raise ValueError("Say what it's for.")
    cost = data.get("cost_cents")
    if cost is not None and cost < 0:
        raise ValueError("The cost can't be negative.")
    row = _find_treat(session, data)
    if row is None:
        row = Treat(client_id=str(data.get("client_id") or "")[:64], room="bridge")
    row.title, row.for_kind, row.for_id, row.for_title, row.cost_cents = title, for_kind, for_id, for_title, cost
    status = data.get("status")
    today = crew_life.local_today(session)
    if status in ("waiting", "earned", "had") and status != row.status:
        row.status = status
        row.earned_on = today if status in ("earned", "had") and row.earned_on is None else (None if status == "waiting" else row.earned_on)
        row.had_on = today if status == "had" else None
    row.updated_at = _now()
    session.add(row)
    session.commit()
    _earn_treats(session, today)
    session.commit()
    session.refresh(row)
    return row


def remove_treat(session: Session, row: Treat) -> None:
    row.archived, row.updated_at = True, _now()
    session.add(row)
    session.commit()


def budget(session: Session, today: date) -> dict:
    """What's spare this month for treats: creative income in so far, less the tax set-aside and treats already had."""
    month = path.history(session, today, months=1)[-1]["total_cents"]
    aside = vault.set_aside(month, vault.tax_percent(session)) or 0
    had = sum(row.cost_cents or 0 for row in session.exec(select(Treat).where(Treat.status == "had", Treat.archived.is_(False))).all()
              if row.had_on and row.had_on.year == today.year and row.had_on.month == today.month)
    return {"income_cents": month, "set_aside_cents": aside, "had_cents": had, "spare_cents": max(0, month - aside - had)}


def fits(row: Treat, spare: dict) -> dict:
    if row.cost_cents is None:
        return {"fits": None, "words": "Add a cost to check it against the Vault"}
    if row.status == "had":
        return {"fits": None, "words": f"Had it, {vault.money(row.cost_cents)}"}
    if row.cost_cents <= spare["spare_cents"]:
        return {"fits": True, "words": f"Fits: {vault.money(spare['spare_cents'])} spare this month"}
    if not spare["income_cents"]:
        return {"fits": False, "words": "Nothing in yet this month"}
    return {"fits": False, "words": f"Not yet: {vault.money(spare['spare_cents'])} spare this month"}


# ---------------------------------------------------------------- the trophy room

def trophy_json(row: Trophy, labels: dict[str, str]) -> dict:
    return {"id": row.id, "key": row.key, "kind": row.kind, "tier": row.tier, "title": row.title, "detail": row.detail,
            "room": row.room, "earned_on": row.earned_on, "seen": row.seen,
            "unlock": {"key": row.unlock_key, "label": labels.get(row.unlock_key, "")} if row.unlock_key else None}


def unlock_json(row: Unlock) -> dict:
    return {"key": row.key, "kind": row.kind, "part": row.part, "option": row.option, "label": row.label,
            "room": row.room, "earned_on": row.earned_on}


def treat_json(row: Treat, spare: dict) -> dict:
    return {"id": row.id, "client_id": row.client_id, "title": row.title, "for_kind": row.for_kind, "for_id": row.for_id,
            "for_title": row.for_title, "cost_cents": row.cost_cents, "status": row.status, "earned_on": row.earned_on,
            "had_on": row.had_on, **{f"budget_{key}": value for key, value in fits(row, spare).items()}}


def screen(session: Session) -> dict:
    today = crew_life.local_today(session)
    check(session, today)
    trophies = list(session.exec(select(Trophy).where(Trophy.archived.is_(False))
                                 .order_by(Trophy.earned_on.desc(), Trophy.id.desc())).all())
    unlocks = list(session.exec(select(Unlock).where(Unlock.archived.is_(False)).order_by(Unlock.id)).all())
    labels = {item["key"]: item["label"] for item in CATALOGUE}
    piece = _next_unlock(session)
    prefs = settings(session)
    spare = budget(session, today)
    treats = [row for row in session.exec(select(Treat).where(Treat.archived.is_(False)).order_by(Treat.id)).all()]
    order = {"earned": 0, "waiting": 1, "had": 2}
    treats.sort(key=lambda row: (order.get(row.status, 3), row.id))
    open_quests = [{"id": row.id, "title": row.title} for row in session.exec(select(Project)).all()
                   if row.status not in quests.FINISHED and not row.is_day_job and vault.HOLDER_TAG not in (row.tags or "").split(",")]
    goals = [{"id": row.id, "title": row.title} for row in session.exec(select(Goal).where(Goal.status == "active")).all()]
    rooms = [{"key": row.key, "name": row.name} for row in session.exec(select(Room).order_by(Room.position, Room.key)).all()]
    return {
        "today": today.isoformat(),
        "counts": {"trophies": sum(row.kind == "trophy" for row in trophies), "badges": sum(row.kind == "badge" for row in trophies),
                   "new": sum(not row.seen for row in trophies)},
        "trophies": [trophy_json(row, labels) for row in trophies],
        "unlocks": [unlock_json(row) for row in unlocks],
        "next_unlock": {"key": piece["key"], "kind": piece["kind"], "label": piece["label"]} if piece else None,
        "decor_per_room": DECOR_PER_ROOM,
        "rooms": rooms,
        "treats_on": prefs.treats_on,
        "treats": [treat_json(row, spare) for row in treats] if prefs.treats_on else [],
        "budget": spare if prefs.treats_on else None,
        "quests": open_quests, "goals": goals,
    }


def mark_seen(session: Session) -> int:
    rows = list(session.exec(select(Trophy).where(Trophy.seen.is_(False))).all())
    for row in rows:
        row.seen = True
        session.add(row)
    session.commit()
    return len(rows)


def bridge_line(session: Session) -> dict | None:
    """For the Bridge button: how many trophies, and how many he hasn't looked at yet."""
    rows = list(session.exec(select(Trophy).where(Trophy.archived.is_(False))).all())
    return {"total": len(rows), "new": sum(not row.seen for row in rows)}


async def rewards_job() -> None:
    """A few times a day (scheduler), so trophies are waiting before he opens the room."""
    from .db import engine
    with Session(engine) as session:
        check(session)
