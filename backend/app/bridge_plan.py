"""The Bridge's plan for right now: a rules-scored top three, what's up next, the morning brief and the inbox.

No AI anywhere here (core principle 1). Every candidate carries a track; the day context decides how loud
each track may be, so day-job work never comes up on a day off and nothing comes up in quiet hours.
How Marcus answered similar suggestions before (done, later, skip) nudges each kind up or down.
"""
from __future__ import annotations

import re
from collections import Counter
from datetime import date, datetime, timedelta, timezone

from sqlmodel import Session, select

from . import daily_briefings, paid_work, quests, rooms, schedule, scout, shuttle, suggestions, vault
from .models import ChecklistHold, Commitment, DailyBriefing, InboxItem, ProjectTask, SuggestionFeedback, SuggestionMute

LEVEL_WEIGHT = {"off": 0.0, "low": 0.5, "on": 1.0, "boost": 1.5}
FEEDBACK_DAYS = 30
TOP = 3

# Words that say where a quick capture belongs. Project names win over all of these.
ROOM_WORDS: tuple[tuple[str, re.Pattern], ...] = (
    ("vault", re.compile(r"(\$\d|\b(invoice|pay|paid|bill|tax|super|budget|refund|bank|transfer|quote)\b)", re.I)),
    ("shuttle", re.compile(r"\b(audition|apply|application|gig|opportunity|pitch|grant|festival|submission|submit)\b", re.I)),
    ("comms", re.compile(r"\b(call|email|e-mail|text|message|reply|ring|dm|whatsapp)\b", re.I)),
    ("navigation", re.compile(r"\b(book|appointment|meeting|schedule|reschedule|dentist|doctor)\b", re.I)),
    ("gym", re.compile(r"\b(run|gym|workout|stretch|swim|walk|exercise|physio)\b", re.I)),
    ("kitchen", re.compile(r"\b(buy|groceries|grocery|shopping|cook|recipe|dinner|lunch|milk|eggs)\b", re.I)),
    ("library", re.compile(r"\b(read|article|podcast|watch|course|learn)\b", re.I)),
    ("quarters", re.compile(r"\b(flynn|kids?|school|playgroup|family|birthday|present|gift)\b", re.I)),
)
ROOM_TRACKS = {"studio": "creative", "shuttle": "creative", "vault": "life"}


# ---------------------------------------------------------------- the inbox

def guess_room(session: Session, text: str) -> tuple[str, int | None]:
    """Where a capture most likely belongs, and the project it names if any. Empty room means the inbox."""
    projects = list(session.exec(select(quests.Project)).all())
    keys = schedule.project_keys([project for project in projects if project.status not in quests.FINISHED])
    project_id = schedule.match_project(text, keys)
    if project_id:
        project = next(row for row in projects if row.id == project_id)
        return rooms.Placer(session).project(project)[0], project_id
    for room, pattern in ROOM_WORDS:
        if pattern.search(text):
            return room, None
    return "", None


def capture(session: Session, text: str, client_id: str = "") -> InboxItem:
    text = text.strip()
    if client_id:
        existing = session.exec(select(InboxItem).where(InboxItem.client_id == client_id)).first()
        if existing:
            return existing
    room, project_id = guess_room(session, text)
    item = InboxItem(text=text[:2000], room=room, track=ROOM_TRACKS.get(room, "life"), project_id=project_id, client_id=client_id)
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


def inbox_json(item: InboxItem, titles: dict[int, str] | None = None) -> dict:
    created = item.created_at if item.created_at.tzinfo else item.created_at.replace(tzinfo=timezone.utc)
    return {"id": item.id, "text": item.text, "status": item.status, "room": item.room, "track": item.track,
            "project_id": item.project_id, "project": (titles or {}).get(item.project_id, "") if item.project_id else "",
            "task_id": item.task_id, "created_at": created.isoformat()}


def open_inbox(session: Session, limit: int = 20) -> list[InboxItem]:
    return list(session.exec(select(InboxItem).where(InboxItem.status == "open").order_by(InboxItem.created_at.desc()).limit(limit)).all())


def make_mission(session: Session, item: InboxItem, project_id: int) -> ProjectTask:
    task = ProjectTask(project_id=project_id, title=item.text[:240], source="capture")
    session.add(task)
    session.commit()
    session.refresh(task)
    project = session.get(quests.Project, project_id)
    item.status, item.task_id, item.project_id = "filed", task.id, project_id
    item.room = rooms.Placer(session).project(project)[0] if project else item.room
    item.updated_at = datetime.now(timezone.utc)
    session.add(item)
    session.commit()
    return task


# ---------------------------------------------------------------- feedback

RESPONSES = ("done", "later", "skip", "not_relevant")
HOLD_DAYS = {"later": 1, "skip": 3, "not_relevant": 7}
MUTE_AFTER = 3  # "not relevant" this many times on the same kind of day quietens that kind there
FOCUS_BONUS = 20.0  # a suggestion under one of this week's focus goals (Sunday planning)

# What each kind of suggestion is called when it's quietened ("Inbox items on office days").
KIND_LABELS = {
    "mission": "Studio missions", "day_job": "Day job missions", "commitment": "Things you said you'd do",
    "inbox": "Inbox items", "warning": "Free-time warnings", "follow_up": "Follow-ups", "deadline": "Deadlines",
    "scout": "Scout picks", "chase": "Invoices to chase", "send_invoice": "Invoices to send", "bill": "Hours to bill",
    "outfit": "Outfit looks", "admin": "Life admin",
}


def record(session: Session, key: str, kind: str, response: str, today: date, day_type: str = "") -> dict | None:
    """Remember the answer. Returns the quietened kind when "not relevant" just tipped it over."""
    if response not in RESPONSES:
        raise ValueError("response must be done, later, skip or not_relevant")
    session.add(SuggestionFeedback(key=key, kind=kind, response=response, day_type=day_type))
    if response in HOLD_DAYS:
        hold = session.get(ChecklistHold, f"bridge:{key}") or ChecklistHold(key=f"bridge:{key}")
        hold.later_until = today + timedelta(days=HOLD_DAYS[response])
        session.add(hold)
    session.commit()
    if response != "not_relevant" or kind == "warning":  # warnings are put off, never quietened
        return None
    mute = session.get(SuggestionMute, f"{kind}:{day_type}")
    if mute is not None and mute.active:
        return mute_json(mute)
    since = datetime(2000, 1, 1, tzinfo=timezone.utc)
    if mute is not None:
        since = mute.updated_at if mute.updated_at.tzinfo else mute.updated_at.replace(tzinfo=timezone.utc)
    count = len(session.exec(select(SuggestionFeedback).where(
        SuggestionFeedback.kind == kind, SuggestionFeedback.day_type == day_type, SuggestionFeedback.response == "not_relevant",
        SuggestionFeedback.created_at > since)).all())
    if count < MUTE_AFTER:
        return None
    mute = mute or SuggestionMute(key=f"{kind}:{day_type}", kind=kind, day_type=day_type)
    mute.active, mute.updated_at = True, datetime.now(timezone.utc)
    session.add(mute)
    session.commit()
    return mute_json(mute)


def muted(session: Session, day_type: str) -> set[str]:
    return {row.kind for row in session.exec(select(SuggestionMute).where(SuggestionMute.active.is_(True), SuggestionMute.day_type == day_type)).all()}


def mute_json(mute: SuggestionMute) -> dict:
    from .day_context import DAY_TYPES
    day = DAY_TYPES.get(mute.day_type, "")
    label = KIND_LABELS.get(mute.kind, mute.kind.replace("_", " ").capitalize())
    return {"key": mute.key, "kind": mute.kind, "day_type": mute.day_type,
            "label": f"{label} on {day.lower()}s" if day else label, "since": mute.updated_at.isoformat(timespec="seconds")}


def mutes(session: Session) -> list[dict]:
    return [mute_json(row) for row in session.exec(select(SuggestionMute).where(SuggestionMute.active.is_(True))
                                                     .order_by(SuggestionMute.updated_at.desc())).all()]


def unmute(session: Session, key: str) -> None:
    mute = session.get(SuggestionMute, key)
    if mute is None or not mute.active:
        raise LookupError("Not quietened")
    mute.active, mute.updated_at = False, datetime.now(timezone.utc)  # answers from here on count afresh
    session.add(mute)
    session.commit()


def _feedback(session: Session, now: datetime) -> dict[str, float]:
    """A per-kind adjustment from the last month: things he does rise, things he skips sink."""
    since = now - timedelta(days=FEEDBACK_DAYS)
    rows = session.exec(select(SuggestionFeedback).where(SuggestionFeedback.created_at >= since.astimezone(timezone.utc))).all()
    done = Counter(row.kind for row in rows if row.response == "done")
    skipped = Counter(row.kind for row in rows if row.response in ("skip", "not_relevant"))
    return {kind: max(-30.0, min(20.0, done[kind] * 4 - skipped[kind] * 6)) for kind in set(done) | set(skipped)}


def _held(session: Session, key: str, today: date) -> bool:
    hold = session.get(ChecklistHold, f"bridge:{key}")
    return bool(hold and hold.later_until and hold.later_until > today)


# ---------------------------------------------------------------- the top three

def _due_words(due: str | None, today: date) -> str:
    if not due:
        return ""
    gap = (date.fromisoformat(due) - today).days
    return "overdue" if gap < 0 else "due today" if gap == 0 else "due tomorrow" if gap == 1 else f"due in {gap} days" if gap <= 21 else ""


# Why a kind of suggestion comes up at all, when its maker didn't say.
KIND_WHY = {
    "follow_up": "a week since you sent it with no reply", "deadline": "a deadline is close", "scout": "a strong match from the Scout",
    "chase": "an invoice is past due", "send_invoice": "a milestone is due to invoice", "bill": "unbilled hours are piling up",
    "outfit": "a dressier event today", "admin": "it's in your pressing list", "warning": "your free time is running short",
}


def why(row: dict, context: dict | None, weight: float, adjust: float) -> str:
    """One plain line saying what put this here: the kind of day, what the suggestion is, a due date, past answers."""
    parts: list[str] = []
    day = ((context or {}).get("day_type") or {}).get("label")
    track = {"day_job": "day job", "creative": "creative work", "life": "life things"}.get(row.get("track", ""), "")
    if day:
        parts.append(day + (f": {track} boosted" if weight > 1 and track else f": {track} turned down" if weight < 1 and track else ""))
    parts += [bit for bit in (row.get("why") or [KIND_WHY.get(row.get("kind", ""), "")]) if bit]
    if adjust >= 8:
        parts.append("you usually do these")
    elif adjust <= -12:
        parts.append("you've passed on a few like this")
    line = " · ".join(parts)
    return line[:1].upper() + line[1:]


def _due_bonus(due: str | None, today: date) -> float:
    if not due:
        return 0.0
    gap = (date.fromisoformat(due) - today).days
    return 40.0 if gap <= 0 else max(0.0, 30.0 - gap * 3)


def candidates(session: Session, today: date) -> list[dict]:
    found: list[dict] = []
    board = quests.board(session, today)
    hero = board.get("hero")
    if hero:
        found.append({"key": f"mission-{hero['mission_id']}", "kind": "mission", "track": "creative", "base": 70.0,
                      "title": hero.get("next_step") or hero["title"], "detail": hero["quest_title"] + (f" · {hero['title']}" if hero.get("next_step") else ""),
                      "room": "studio", "mission_id": hero["mission_id"], "quest_id": hero["quest_id"], "bonus": _due_bonus(hero.get("due_date"), today),
                      "why": ["your hero quest's next step", _due_words(hero.get("due_date"), today)]})
    for row in quests.next_missions(session, today, skip={hero["mission_id"]} if hero else None, limit=4):
        found.append({"key": f"mission-{row['mission_id']}", "kind": "mission", "track": "creative", "base": 45.0,
                      "title": row["title"], "detail": " · ".join(bit for bit in (row["quest"], row["detail"]) if bit),
                      "room": "studio", "mission_id": row["mission_id"], "quest_id": row["quest_id"], "bonus": 0.0,
                      "why": [f"next up in {row['quest']}" if row.get("quest") else "next up in an active quest"]})
    for row in quests.day_job_missions(session, today, limit=2):
        found.append({"key": f"mission-{row['mission_id']}", "kind": "day_job", "track": "day_job", "base": 60.0,
                      "title": row.get("next_step") or row["title"], "detail": row.get("quest") or "Day job",
                      "room": "vault", "mission_id": row["mission_id"], "quest_id": row.get("quest_id"), "bonus": 0.0,
                      "why": ["day job work"]})
    for item in session.exec(select(Commitment).where(Commitment.for_date == today, Commitment.status == "open")).all():
        found.append({"key": f"commitment-{item.id}", "kind": "commitment", "track": item.track or "life", "base": 65.0,
                      "title": item.title, "detail": "You said you'd do this today", "room": "bridge", "commitment_id": item.id, "bonus": 0.0,
                      "why": ["you said you'd do it today"]})
    for item in session.exec(select(InboxItem).where(InboxItem.status == "open").order_by(InboxItem.created_at).limit(3)).all():
        age = (datetime.now(timezone.utc) - (item.created_at if item.created_at.tzinfo else item.created_at.replace(tzinfo=timezone.utc))).days
        found.append({"key": f"inbox-{item.id}", "kind": "inbox", "track": item.track or "life", "base": 30.0 + min(20, age * 4),
                      "title": item.text, "detail": "From your inbox", "room": item.room or "bridge", "inbox_id": item.id, "bonus": 0.0,
                      "why": [f"in your inbox {age} days" if age > 1 else "new in your inbox"]})
    found += shuttle.follow_up_candidates(session, datetime.now(timezone.utc))
    found += scout.bridge_candidates(session, today)
    found += vault.chase_candidates(session, today)
    found += paid_work.bridge_candidates(session, today)
    try:
        from . import quarters
        found += quarters.bridge_candidates(session, today)
    except Exception:  # life admin must never stop the Bridge
        pass
    try:
        from . import outfits
        found += outfits.bridge_candidates(session, today)
    except Exception:  # the outfit card is a nice-to-have; it must never stop the Bridge
        pass
    try:
        for row in suggestions.build(session)[:2]:
            found.append({"key": f"suggestion-{row['key']}", "kind": "warning", "track": "creative", "base": row["weight"] * 0.6,
                          "title": row["title"], "detail": row["body"], "room": "studio", "quest_id": row.get("quest_id"), "bonus": 0.0})
    except Exception:  # free-time maths must never stop the Bridge
        pass
    return found


def top_three(session: Session, context: dict | None, today: date, now: datetime | None = None) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    tracks = (context or {}).get("tracks") or {"day_job": "on", "creative": "on", "life": "on"}
    if (context or {}).get("quiet"):
        return []
    adjust = _feedback(session, now)
    quiet = muted(session, ((context or {}).get("day_type") or {}).get("key", ""))
    try:
        from . import week_plan
        focus = week_plan.focus_quests(session, today)
    except Exception:  # the week's focus is a nudge; it must never stop the Bridge
        focus = {}
    scored, seen = [], set()
    for row in candidates(session, today):
        if row["key"] in seen or row["kind"] in quiet or _held(session, row["key"], today):
            continue
        seen.add(row["key"])
        weight = LEVEL_WEIGHT.get(tracks.get(row["track"], "on"), 1.0)
        if weight == 0:
            continue
        score = (row["base"] + row.pop("bonus", 0.0)) * weight + adjust.get(row["kind"], 0.0)
        goal = focus.get(row.get("quest_id") or 0)
        if goal and row["kind"] != "warning":
            score += FOCUS_BONUS * weight
            row["why"] = [f"this week's focus: {goal}", *(row.get("why") or [])]
        reason = why(row, context, weight, adjust.get(row["kind"], 0.0))
        row.pop("why", None)
        scored.append({**row, "score": round(score, 1), "why": reason})
    scored.sort(key=lambda row: -row["score"])
    # Not three of the same kind if there's anything else worth seeing.
    picked: list[dict] = []
    for row in scored:
        if len(picked) < TOP and sum(item["kind"] == row["kind"] for item in picked) < 2:
            picked.append(row)
    picked += [row for row in scored if row not in picked][: TOP - len(picked)]
    return picked[:TOP]


# ---------------------------------------------------------------- up next and the brief

def up_next(session: Session, today: date, skip: set[int]) -> list[dict]:
    return [{"mission_id": row["mission_id"], "title": row["title"], "quest": row["quest"], "quest_id": row["quest_id"],
             "detail": row["detail"], "room": "studio"} for row in quests.next_missions(session, today, skip=skip, limit=4)]


def morning_brief(session: Session, today: date) -> dict | None:
    row = session.exec(select(DailyBriefing).where(DailyBriefing.date_key == today.isoformat())).first()
    if row is None:
        return None
    content = daily_briefings.briefing_json(row)["content"]
    return {"date": today.isoformat(), "summary": content.get("summary", ""), "crew_notes": content.get("crew_notes", []),
            "events_today": [{"title": event.get("title", ""), "start_at": event.get("start_at")} for event in content.get("events", [])
                             if event.get("local_date") == today.isoformat()][:6]}
