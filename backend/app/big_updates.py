"""Big updates in Main Chat: one message with several changes becomes a card of separate, approvable items.

Marcus can approve items one at a time or all at once. If he replies instead,
the reply corrects whatever is still waiting and a fresh card replaces it.
Nothing changes until an item is approved.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlmodel import Session, select

from . import approvals, calendar_service, chat_model, crew_life, tools
from .models import CalendarEvent, CrewMember, Project, ProjectTask, ProposedBlock, TeamChatMessage

log = logging.getLogger(__name__)

TOOL = "update_batch"
KIND_WORDS = r"\b(?:meeting|catch[- ]?up|session|rehearsal|class|lesson|practice|standup|stand-up)s?\b"
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
CHANGE_TYPES = ["quest_status", "quest_deadline", "mission_status", "mission_due", "add_mission", "add_event", "weekly_event", "record_income", "unclear"]
OPEN = {"pending", "needs_info", "failed"}

SIGNAL = re.compile(
    r"\b(?:finish(?:ed)?|done|complete(?:d)?|wrapped|over|add(?:ed)?|put|book(?:ed)?|move(?:d)?|push(?:ed)?|shift(?:ed)?|"
    r"change(?:d)?|now|start(?:ed)?|in progress|underway|deadline|due|cancel(?:led)?|paus(?:e|ed)|got paid|received|"
    r"every|weekly|on (?:mon|tues|wednes|thurs|fri|satur|sun)days?|on the \d{1,2}(?:st|nd|rd|th)?)\b", re.I)

SCHEMA = [{"type": "function", "function": {
    "name": "propose_changes",
    "description": "List every separate change Marcus's message asks for, one item per change, matched to the Starship records.",
    "parameters": {"type": "object", "properties": {
        "about_these_changes": {"type": "boolean", "description": "False if the message isn't asking for changes to Starship (or, when correcting, isn't about the waiting changes)."},
        "reply": {"type": "string", "description": "One short, natural line to Marcus (call him 'you') in your own voice introducing the list. No list in it."},
        "remove": {"type": "array", "items": {"type": "string"}, "description": "Only when correcting: ids of waiting changes his reply cancels."},
        "changes": {"type": "array", "items": {"type": "object", "properties": {
            "type": {"type": "string", "enum": CHANGE_TYPES, "description": (
                "quest_status: a quest is finished (done), in progress (active) or paused. quest_deadline: a quest's new deadline. "
                "mission_status / mission_due: the same for one mission. add_mission: new mission in a quest. "
                "add_event: a one-off event on a date (a gala, a gig). weekly_event: something that happens every week on a weekday. "
                "record_income: money received for a quest. unclear: something you can't match to the records; say what in title.")},
            "quest_id": {"type": "integer"}, "mission_id": {"type": "integer"},
            "quest": {"type": "string", "description": "The quest's name exactly as recorded, as well as its id."},
            "mission": {"type": "string", "description": "The mission's name exactly as recorded, when the change is about a mission."},
            "status": {"type": "string", "enum": ["done", "active", "paused", "todo", "in_progress"]},
            "date": {"type": "string", "description": "YYYY-MM-DD, worked out from the date list. 'the 5th' means the next 5th that hasn't passed."},
            "title": {"type": "string", "description": "Just the name, e.g. 'Gala' or 'JetLance meeting'. No dates, days or 'every'."},
            "weekday": {"type": "string", "enum": WEEKDAYS},
            "start_time": {"type": "string", "description": "HH:MM, 24 hour. Only when Marcus or the calendar gives it."},
            "end_time": {"type": "string", "description": "HH:MM, 24 hour."},
            "amount": {"type": "number"},
            "quote": {"type": "string", "description": "Marcus's words this change comes from."},
        }, "required": ["type", "quote"]}},
    }, "required": ["about_these_changes", "reply", "changes"]},
}}]


def looks_like_big_update(content: str) -> bool:
    """Two or more separate change requests in one message, said as news rather than asked as a question."""
    text = content.strip()
    if len(text) < 40 or text.endswith("?"):
        return False
    clauses = [part for part in re.split(r"[.;\n!]+|,\s*(?:and\s+|also\s+)?|\s+and\s+(?=\w+\s+(?:is|are|was|has|meetings?|deadline)\b)|\balso\b", text) if part.strip()]
    return sum(bool(SIGNAL.search(part)) for part in clauses) >= 2


def _zone(session: Session) -> ZoneInfo:
    from .notifications import settings_for
    try:
        return ZoneInfo(settings_for(session).timezone)
    except Exception:
        return ZoneInfo(calendar_service.working_hours()["timezone"])


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _records(session: Session) -> str:
    quests = {quest.id: quest for quest in session.exec(select(Project).where(Project.status != "archived")).all()}
    lines = []
    for quest in sorted(quests.values(), key=lambda item: (item.status == "done", item.title.casefold())):
        inside = f", inside quest {quest.parent_id}" if quest.parent_id in quests else ""
        deadline = f", deadline {quest.deadline.isoformat()}" if quest.deadline else ""
        lines.append(f"Quest {quest.id}: {quest.title} ({quest.quest_type} quest, {quest.status}{', active' if quest.quest_active else ''}{deadline}{inside})")
    missions = session.exec(select(ProjectTask).where(ProjectTask.status != "done").order_by(ProjectTask.project_id, ProjectTask.id)).all()
    for task in missions:
        if task.project_id in quests:
            due = f", due {task.due_date.isoformat()}" if task.due_date else ""
            lines.append(f"  Mission {task.id} in quest {task.project_id}: {task.title} ({task.status}{due})")
    return "\n".join(lines) or "No quests yet."


def _prompt(session: Session, member: CrewMember) -> str:
    today = crew_life.local_today(session)
    return f"""You are {member.name}, {member.role}, on Marcus's crew in Starship. Marcus has sent several updates at once.
Split his message into separate changes, one item per change, and match each to the Starship records below by id.
Today is {today:%A %d %B %Y} ({today.isoformat()}). Dates (look weekdays up here, never guess them): {crew_life.date_strip(session, 45)}
Rules:
- Only include what Marcus actually said. Never invent changes, times or dates.
- A finished project or show is quest_status done. "In progress", "started" or "working on" is quest_status active.
- A date change and a status change on the same quest are two separate items.
- "X meetings are on Tuesdays" or "every Tuesday" is weekly_event; leave start_time empty unless he says it.
- If something can't be matched, use type unclear and say what you couldn't place in title.

Starship records:
{_records(session)}

Calendar:
{calendar_service.context(session)}"""


def _date(value) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10]) if value else None
    except ValueError:
        return None


def _clock(value) -> time | None:
    match = re.fullmatch(r"\s*(\d{1,2})(?::(\d{2}))?\s*([ap]\.?m\.?)?\s*", str(value or ""), re.I)
    if not match:
        return None
    hour, minute = int(match.group(1)), int(match.group(2) or 0)
    if match.group(3):
        hour = hour % 12 + (12 if match.group(3).lower().startswith("p") else 0)
    return time(hour, minute) if hour < 24 and minute < 60 else None


def _words(title: str) -> set[str]:
    return {word for word in re.findall(r"[a-z0-9]+", title.casefold()) if len(word) > 2} - {"meeting", "meetings", "the", "and", "with", "catch", "weekly"}


def _when(day: date, start: time | None, end: time | None) -> str:
    text = f"{day:%a %d %b}"
    if start:
        text += f", {start.strftime('%-I:%M %p').lower()}"
        if end:
            text += f"–{end.strftime('%-I:%M %p').lower()}"
    return text


def _weekly_plan(session: Session, raw: dict, today: date) -> dict:
    """Find the existing meeting this replaces, borrow its time, and check the new weekday for clashes."""
    zone = _zone(session)
    title = str(raw.get("title") or "").strip() or "Meeting"
    weekday = WEEKDAYS.index(raw["weekday"]) if raw.get("weekday") in WEEKDAYS else None
    if weekday is None:
        return {"error": "Which day of the week?"}
    start, end = _clock(raw.get("start_time")), _clock(raw.get("end_time"))
    now = datetime.now(timezone.utc)
    upcoming = session.exec(select(CalendarEvent).where(CalendarEvent.start_at >= now, CalendarEvent.start_at < now + timedelta(days=28),
                                                        CalendarEvent.all_day.is_(False)).order_by(CalendarEvent.start_at)).all()
    wanted = _words(title)
    kind_word = re.search(KIND_WORDS, title, re.I)
    similar = [event for event in upcoming if wanted and wanted & _words(event.title)
               and (kind_word is None or re.search(KIND_WORDS, event.title, re.I))]
    existing = next((event for event in similar if _aware(event.start_at).astimezone(zone).weekday() != weekday), None)
    already = next((event for event in similar if _aware(event.start_at).astimezone(zone).weekday() == weekday), None)
    model = existing or already
    if model and start is None:
        start = _aware(model.start_at).astimezone(zone).time()
        end = end or _aware(model.end_at).astimezone(zone).time()
    if start and end is None:
        end = (datetime.combine(today, start) + timedelta(hours=1)).time()
    first = today + timedelta(days=(weekday - today.weekday()) % 7 or 7)
    plan = {"title": title, "weekday": WEEKDAYS[weekday], "first_date": first.isoformat(),
            "start_time": start.strftime("%H:%M") if start else "", "end_time": end.strftime("%H:%M") if end else "", "quest_id": raw.get("quest_id")}
    notes = []
    if already:
        plan["already"] = f"“{already.title}” is already on your calendar on {_when(_aware(already.start_at).astimezone(zone).date(), None, None)}"
    if existing:
        local = _aware(existing.start_at).astimezone(zone)
        plan["move_from"] = {"title": existing.title, "calendar": existing.calendar_name, "when": f"{local:%A}s, {local.strftime('%-I:%M %p').lower()}",
                             "next": local.date().isoformat()}
        notes.append(f"Your current “{existing.title}” is on {local:%A}s ({existing.calendar_name or 'calendar'}). "
                     f"Starship can't move events it didn't make, so move or delete that one yourself.")
    if start and end:
        clashes = []
        for week in range(4):
            day = first + timedelta(days=7 * week)
            slot_start = datetime.combine(day, start, zone).astimezone(timezone.utc)
            slot_end = datetime.combine(day, end, zone).astimezone(timezone.utc)
            for event in upcoming:
                if existing is not None and event.id == existing.id:
                    continue
                if _aware(event.start_at) < slot_end and _aware(event.end_at) > slot_start:
                    clashes.append(f"{event.title} on {day:%a %d %b}")
        if clashes:
            notes.append("Clashes with " + "; ".join(clashes[:3]) + ("…" if len(clashes) > 3 else "") + ".")
    plan["notes"] = notes
    return plan


GENERIC = {"the", "and", "for", "with", "now", "new", "project", "quest", "mission", "deadline", "meeting", "meetings", "this", "that", "its", "it's"}


def _match(rows: list, raw_id, *texts: str):
    """The record the model meant: its id when valid, else the one whose name best matches what Marcus said."""
    by_id = {row.id: row for row in rows}
    try:
        if raw_id is not None and int(raw_id) in by_id:
            return by_id[int(raw_id)]
    except (TypeError, ValueError):
        pass
    said = set(re.findall(r"[a-z0-9]+", " ".join(text for text in texts if text).casefold()))
    scored = []
    for row in rows:
        words = {word for word in re.findall(r"[a-z0-9]+", row.title.casefold()) if len(word) > 2 and word not in GENERIC}
        if words and words & said:
            scored.append((len(words & said) / len(words), row))
    scored.sort(key=lambda pair: -pair[0])
    if scored and (len(scored) == 1 or scored[0][0] > scored[1][0]):
        return scored[0][1]
    return None


def _clean_title(title: str) -> str:
    title = re.sub(r"\b(?:every|weekly|on)\s+(?:mon|tues|wednes|thurs|fri|satur|sun)days?\b|\bweekly\b|\bevery week\b", "", title, flags=re.I)
    title = re.sub(r"\b(?:on\s+)?(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*\s+\d{1,2}(?:st|nd|rd|th)?\s+\w+(?:\s+\d{4})?\b|\bon the \d{1,2}(?:st|nd|rd|th)?\b", "", title, flags=re.I)
    title = re.sub(r"\s+(?:event)\s*$", "", " ".join(title.split()), flags=re.I).strip(" .,-")
    title = re.sub(r"meetings\b", "meeting", title, flags=re.I)
    return title[:1].upper() + title[1:] if title else ""


def _said_date(quote: str, model_date: date | None, today: date) -> date | None:
    """'The 5th' means the next 5th that hasn't passed, whatever the model worked out."""
    match = re.search(r"\b(?:the\s+)?(\d{1,2})(?:st|nd|rd|th)\b", quote, re.I)
    if not match:
        return model_date
    day = int(match.group(1))
    if model_date and model_date.day == day and model_date >= today:
        return model_date
    year, month = today.year, today.month
    for _ in range(13):
        try:
            candidate = date(year, month, day)
            if candidate >= today:
                return candidate
        except ValueError:
            pass
        month, year = (1, year + 1) if month == 12 else (month + 1, year)
    return model_date


def _said_status(quote: str) -> str | None:
    text = quote.casefold()
    if re.search(r"\b(?:finish(?:ed)?|done|complete(?:d)?|wrapped|over|closed)\b", text):
        return "done"
    if re.search(r"\b(?:paus(?:e|ed)|on hold|shelv(?:e|ed))\b", text):
        return "paused"
    if re.search(r"\b(?:in progress|start(?:ed)?|underway|working on|active|going)\b", text):
        return "active"
    return None


def _item(session: Session, raw: dict, today: date) -> dict:
    """Turn one extracted change into a card item with a ready action, or a question when something is missing."""
    kind = raw.get("type")
    quote = str(raw.get("quote") or "").strip().rstrip(".")[:300]
    item = {"type": kind, "quote": quote, "summary": "", "details": [], "warning": "", "action": None, "status": "pending", "error": ""}
    quests = list(session.exec(select(Project).where(Project.status != "archived")).all())
    quest = _match(quests, raw.get("quest_id"), raw.get("quest"), quote if kind != "add_event" else "")
    mission = None
    if kind in {"mission_status", "mission_due"}:
        open_missions = list(session.exec(select(ProjectTask).where(ProjectTask.status != "done")).all())
        mission = _match(open_missions, raw.get("mission_id"), raw.get("mission"), quote)
    raw = dict(raw)
    if not raw.get("weekday"):
        found = re.search(r"\b(mon|tues|wednes|thurs|fri|satur|sun)day", quote, re.I)
        raw["weekday"] = f"{found.group(1).capitalize()}day" if found else None
    if not raw.get("title") and kind == "weekly_event":
        found = re.search(r"([A-Z][\w&'-]*(?:\s+[A-Z][\w&'-]*)*)\s+(meetings?|catch[- ]?ups?|sessions?|rehearsals?|classes|class|lessons?)\b", quote)
        raw["title"] = f"{found.group(1)} {found.group(2)}" if found else ""
    if raw.get("title"):
        raw["title"] = _clean_title(str(raw["title"]))
    if not raw.get("start_time"):
        found = re.search(r"\b(\d{1,2}(?::\d{2})?\s*[ap]\.?m\.?)", quote, re.I)
        raw["start_time"] = found.group(1) if found else ""
    if kind in {"quest_status", "mission_status"} and not raw.get("status"):
        said = _said_status(quote)
        raw["status"] = ("in_progress" if said == "active" else "todo" if said == "paused" else said) if kind == "mission_status" else said
    when = _said_date(quote, _date(raw.get("date")), today) if kind != "record_income" else _date(raw.get("date"))

    def ask(question: str) -> dict:
        item.update(status="needs_info", summary=item["summary"] or question, warning=question)
        return item

    item["key"] = f"{kind}:{quest.id if quest else ''}:{mission.id if mission else ''}:{_clean_title(str(raw.get('title') or '')).casefold()}"
    if kind in {"quest_status", "quest_deadline", "record_income"}:
        item["key"] = f"{kind}:{quest.id if quest else quote.casefold()}"
    elif kind in {"mission_status", "mission_due"}:
        item["key"] = f"{kind}:{mission.id if mission else quote.casefold()}"
    elif kind in {"add_event", "weekly_event"}:
        item["key"] = f"{kind}:{' '.join(sorted(_words(str(raw.get('title') or quote))))}"
    if when and when < today and kind not in {"record_income"}:
        item["warning"] = f"{when:%a %d %b} has already passed."
    if kind == "quest_status":
        status = raw.get("status") if raw.get("status") in {"done", "active", "paused"} else None
        if quest is None or status is None:
            return ask(f"I couldn't tell which quest “{quote}” means.")
        changes = {"status": status, "quest_active": status == "active"}
        if status == "done":
            changes["progress"] = 100
        verb = {"done": "Finish", "active": "Mark in progress", "paused": "Pause"}[status]
        item.update(summary=f"{verb}: {quest.title}", details=[["Quest", quest.title], ["Now", {"done": "Finished", "active": "In progress, active", "paused": "Paused"}[status]]],
                    action={"tool": "update_project", "arguments": {"project_id": quest.id, "changes": changes}})
    elif kind == "quest_deadline":
        if quest is None or when is None:
            return ask(f"I couldn't work out the quest or date in “{quote}”.")
        item.update(summary=f"{quest.title} deadline → {when:%a %d %b}", details=[["Quest", quest.title], ["Was", f"{quest.deadline:%a %d %b}" if quest.deadline else "No deadline"], ["Now", f"{when:%a %d %b %Y}"]],
                    action={"tool": "update_project", "arguments": {"project_id": quest.id, "changes": {"deadline": when.isoformat(), "deadline_status": "confirmed"}}})
    elif kind == "mission_status":
        status = raw.get("status") if raw.get("status") in {"todo", "in_progress", "done"} else None
        if mission is None or status is None:
            return ask(f"I couldn't tell which mission “{quote}” means.")
        label = {"todo": "To do", "in_progress": "In progress", "done": "Done"}[status]
        item.update(summary=f"{mission.title} → {label.lower()}", details=[["Mission", mission.title], ["Now", label]],
                    action={"tool": "update_project_task", "arguments": {"task_id": mission.id, "changes": {"status": status}}})
    elif kind == "mission_due":
        if mission is None or when is None:
            return ask(f"I couldn't work out the mission or date in “{quote}”.")
        item.update(summary=f"{mission.title} due → {when:%a %d %b}", details=[["Mission", mission.title], ["Now due", f"{when:%a %d %b %Y}"]],
                    action={"tool": "update_project_task", "arguments": {"task_id": mission.id, "changes": {"due_date": when.isoformat()}}})
    elif kind == "add_mission":
        title = str(raw.get("title") or "").strip()
        if quest is None or not title:
            return ask(f"Which quest should “{title or quote}” go in?")
        start = _clock(raw.get("start_time"))
        args = {"project_id": quest.id, "title": title[:240], "due_date": when.isoformat() if when else None,
                "kind": "fixed" if start else "work", "start_time": start.strftime("%H:%M") if start else ""}
        item.update(summary=f"New mission in {quest.title}: {title}", details=[["Quest", quest.title]] + ([["Date", _when(when, start, None)]] if when else []),
                    action={"tool": "create_project_task", "arguments": args})
    elif kind == "add_event":
        title = str(raw.get("title") or "").strip()
        if not title or when is None:
            return ask(f"What's the event and which day, in “{quote}”?")
        start, end = _clock(raw.get("start_time")), _clock(raw.get("end_time"))
        if start and end is None:
            end = (datetime.combine(when, start) + timedelta(hours=2)).time()
        args = {"title": title[:240], "date": when.isoformat(), "start_time": start.strftime("%H:%M") if start else "",
                "end_time": end.strftime("%H:%M") if end else "", "quest_id": quest.id if quest else None}
        details = [["When", _when(when, start, end) if start else f"{when:%a %d %b} (all day)"]] + ([["Quest", quest.title]] if quest else [])
        zone = _zone(session)
        if start and end:
            slot_start, slot_end = datetime.combine(when, start, zone).astimezone(timezone.utc), datetime.combine(when, end, zone).astimezone(timezone.utc)
            clash = session.exec(select(CalendarEvent).where(CalendarEvent.start_at < slot_end, CalendarEvent.end_at > slot_start, CalendarEvent.all_day.is_(False))).first()
            if clash:
                item["warning"] = f"Clashes with {clash.title}."
        item.update(summary=f"Add {title} on {when:%a %d %b}", details=details, action={"tool": "calendar_event", "arguments": args})
    elif kind == "weekly_event":
        plan = _weekly_plan(session, raw, today)
        if plan.get("error"):
            return ask(plan["error"])
        if quest:
            plan["quest_id"] = quest.id
        if not plan["start_time"]:
            item["summary"] = f"{plan['title']} every {plan['weekday']}"
            return ask(f"What time are the {plan['weekday']} {plan['title']}s? There's no existing one on the calendar to copy the time from.")
        start, end = _clock(plan["start_time"]), _clock(plan["end_time"])
        item.update(summary=f"{plan['title']} every {plan['weekday']}, {start.strftime('%-I:%M %p').lower()}",
                    details=[["Starts", _when(date.fromisoformat(plan["first_date"]), start, end)], ["Repeats", f"Every {plan['weekday']}"]]
                            + ([["Currently", f"{plan['move_from']['title']}, {plan['move_from']['when']}"]] if plan.get("move_from") else []),
                    warning=" ".join(plan["notes"]), action={"tool": "weekly_event", "arguments": plan})
        if plan.get("already"):
            item.update(status="needs_info", warning=f"{plan['already']}, so it may already be set up. Reply if you still want it added.")
    elif kind == "record_income":
        proposal = approvals.build_proposal(session, "record_received_income", {
            "project_id": quest.id if quest else 0, "amount": raw.get("amount"), "received_on": (when or today).isoformat()})
        if "error" in proposal:
            return ask(proposal["error"])
        item.update(summary=proposal["summary"], details=[["Quest", quest.title], ["Amount", f"${float(raw['amount']):,.2f}"]], action=proposal["action"])
    else:
        return ask(str(raw.get("title") or f"I couldn't place “{quote}”."))
    return item


async def _extract(session: Session, member: CrewMember, messages: list[dict]) -> dict | None:
    completion = await chat_model.complete(session, member, messages, tool_schemas=SCHEMA, force_tool="propose_changes", max_output=1500)
    call = next((call for call in completion.tool_calls if call["name"] == "propose_changes"), None)
    if call is None:
        return None
    args = call.get("arguments") or {}
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            return None
    args["_provider"], args["_model"] = completion.provider, completion.model
    return args


def _post(session: Session, member: CrewMember, request: str, reply: str, raw_changes: list, provider: str, model: str,
          previous: list[str] | None = None, waiting: list[dict] | None = None) -> TeamChatMessage | None:
    """Post the card. When correcting, waiting items carry over unless a new item replaces the same change."""
    today = crew_life.local_today(session)
    items = []
    for raw in raw_changes or []:
        if not isinstance(raw, dict) or raw.get("type") not in CHANGE_TYPES:
            continue
        try:
            items.append(_item(session, raw, today))
        except Exception:
            log.exception("Couldn't build a change item")
            items.append({"type": "unclear", "quote": str(raw.get("quote", ""))[:300], "summary": "I couldn't prepare this one.", "details": [],
                          "warning": "Reply with it again in different words.", "action": None, "status": "needs_info", "error": ""})
    if waiting:
        fresh = {item.get("key"): item for item in items}
        merged = [fresh.pop(old.get("key"), None) or dict(old) for old in waiting]
        items = merged + [item for item in items if item.get("key") in fresh]
    seen, unique = set(), []
    for item in items:  # a model that ignores "keep" and repeats an item shouldn't show it twice
        if item["summary"] not in seen:
            seen.add(item["summary"])
            unique.append(item)
    items = unique
    if not items:
        return None
    for index, item in enumerate(items, start=1):
        item["id"] = str(index)
    reply = reply.strip()
    if not reply or re.search(r"\b(?:Marcus|his|he)\b", reply):  # talk to him, not about him
        reply = "Fixed. Here's what's still waiting." if waiting else "Here's what I took from that. Check each one."
    lines = [reply]
    message = TeamChatMessage(role="assistant", speaker=member.name, provider=provider, model_name=model, kind="update_batch",
                              content="\n".join(lines), approval_status="pending",
                              approval_action=json.dumps({"tool": TOOL, "arguments": {"request": request, "items": items, "approved_before": previous or []}}, ensure_ascii=False))
    session.add(message)
    session.commit()
    session.refresh(message)
    return message


def lead(session: Session) -> CrewMember:
    crew = [member for member in session.exec(select(CrewMember).order_by(CrewMember.name)).all() if member.active]
    return next((member for member in crew if member.name == "Eleanor"), crew[0] if crew else CrewMember(name="The Crew", backend="ollama"))


async def propose(session: Session, content: str, member: CrewMember | None = None) -> TeamChatMessage | None:
    """Turn a multi-change message into one card of separate proposals. None when it isn't one."""
    member = member or lead(session)
    found = await _extract(session, member, [{"role": "system", "content": _prompt(session, member)}, {"role": "user", "content": content}])
    if not found or not found.get("about_these_changes", True):
        return None
    return _post(session, member, content, str(found.get("reply") or ""), found.get("changes") or [], found["_provider"], found["_model"])


def waiting_batch(session: Session) -> TeamChatMessage | None:
    """The update card Marcus is replying to: the newest crew message, still with items waiting."""
    latest = session.exec(select(TeamChatMessage).where(TeamChatMessage.role == "assistant").order_by(TeamChatMessage.id.desc()).limit(1)).first()
    if latest is None or latest.kind != "update_batch" or latest.approval_status != "pending":
        return None
    return latest


def _items(message: TeamChatMessage) -> tuple[dict, list[dict]]:
    action = json.loads(message.approval_action)
    return action, action["arguments"]["items"]


async def correct(session: Session, message: TeamChatMessage, content: str) -> TeamChatMessage | None:
    """Marcus said what was wrong: redo only the items still waiting, as a fresh card."""
    action, items = _items(message)
    waiting = [item for item in items if item["status"] in OPEN]
    done = [item["summary"] for item in items if item["status"] == "approved"]
    member = session.exec(select(CrewMember).where(CrewMember.name == message.speaker)).first() or lead(session)
    listing = "\n".join(f"- id {item['id']}: {item['summary']}" + (f" (needs: {item['warning']})" if item["status"] == "needs_info" else "") + f" [from: {item['quote']}]" for item in waiting)
    prompt = (_prompt(session, member) + f"\n\nMarcus's original message: {action['arguments']['request']}\n"
              + (f"Already approved and saved (don't include these again): {'; '.join(done)}\n" if done else "")
              + f"These changes are still waiting for his approval:\n{listing}\n"
              "He has now replied. If the reply corrects, answers, adds to or cancels any of the waiting changes: return in changes only the "
              "corrected, answered or new ones (complete, with every detail, not just the part that changed), and put the ids of any he cancels in remove. "
              "Waiting changes you don't mention stay as they are. If the reply is about something else, set about_these_changes to false.")
    found = await _extract(session, member, [{"role": "system", "content": prompt}, {"role": "user", "content": content}])
    if not found or not found.get("about_these_changes", True):
        return None
    removed = {str(value) for value in found.get("remove") or []}
    carried = [dict(item) for item in waiting if item["id"] not in removed]
    for item in waiting:
        item["status"] = "replaced"
    message.approval_action = json.dumps(action, ensure_ascii=False)
    message.approval_status = "done"
    session.add(message)
    session.commit()
    fresh = _post(session, member, action["arguments"]["request"] + "\n" + content, str(found.get("reply") or "Fixed. Here's what's left."),
                  found.get("changes") or [], found["_provider"], found["_model"], previous=done, waiting=carried)
    if fresh is None:
        session.add(TeamChatMessage(role="assistant", speaker=member.name, content="Got it, I've dropped those. Nothing else is waiting."))
        session.commit()
    return fresh or message


def _write_calendar(title: str, start_at, end_at, description: str, weekly: bool = False) -> str:
    return calendar_service.create_event(title, start_at, end_at, description, weekly=weekly)


async def _apply(session: Session, item: dict, speaker: str) -> str:
    """Apply one item. Returns a short note to show beside it, if any."""
    action = item["action"]
    tool, args = action["tool"], action["arguments"]
    if tool not in {"calendar_event", "weekly_event"}:
        approvals.apply_action(session, json.loads(json.dumps(action)))
        session.commit()
        return ""
    zone = _zone(session)
    if tool == "calendar_event":
        day = date.fromisoformat(args["date"])
        start, end = _clock(args.get("start_time")), _clock(args.get("end_time"))
        note = ""
        if args.get("quest_id") and session.get(Project, int(args["quest_id"])):
            tools.create_project_task(session, int(args["quest_id"]), ProjectTask(title=args["title"], kind="fixed", due_date=day,
                                                                                    start_time=start.strftime("%H:%M") if start else ""), source="crew")
            note = "Booked in the quest."
        if start and end:
            start_at, end_at = datetime.combine(day, start, zone), datetime.combine(day, end, zone)
        else:
            start_at, end_at = day, day + timedelta(days=1)
        try:
            uid = await asyncio.to_thread(_write_calendar, args["title"], start_at, end_at, f"Added by {speaker} in Starship.")
        except Exception as exc:
            if note:
                return note + " Not on your calendar: " + (str(exc) if isinstance(exc, RuntimeError) else "couldn't reach it.")
            raise ValueError(str(exc) if isinstance(exc, RuntimeError) else "Couldn't reach your calendar.") from exc
        _remember(session, args["title"], start_at, end_at, uid, project_id=args.get("quest_id"), speaker=speaker, all_day=not (start and end))
        return (note + " " if note else "") + "On your calendar."
    first = date.fromisoformat(args["first_date"])
    start_at = datetime.combine(first, _clock(args["start_time"]), zone)
    end_at = datetime.combine(first, _clock(args["end_time"]), zone)
    try:
        uid = await asyncio.to_thread(_write_calendar, args["title"], start_at, end_at, f"Every {args['weekday']}. Added by {speaker} in Starship.", True)
    except Exception as exc:
        raise ValueError(str(exc) if isinstance(exc, RuntimeError) else "Couldn't reach your calendar.") from exc
    _remember(session, args["title"], start_at, end_at, uid, project_id=args.get("quest_id"), speaker=speaker)
    moved = args.get("move_from")
    return f"On your calendar every {args['weekday']}." + (f" Remember to move or delete “{moved['title']}” on {moved['when']}." if moved else "")


def _remember(session: Session, title: str, start_at, end_at, uid: str, project_id=None, speaker: str = "", all_day: bool = False) -> None:
    if all_day:
        start_at = datetime.combine(start_at, time(0), timezone.utc)
        end_at = datetime.combine(end_at, time(0), timezone.utc)
    block = ProposedBlock(title=title, start_at=start_at.astimezone(timezone.utc), end_at=end_at.astimezone(timezone.utc), status="approved",
                          created_by=speaker or "crew", external_uid=uid, project_id=int(project_id) if project_id else None, reason="From a Main Chat update")
    session.add(block)
    calendar_service.remember_created_event(session, block, uid)
    session.commit()


async def resolve(session: Session, message: TeamChatMessage, approved: bool, selected: list[str] | None = None) -> TeamChatMessage:
    """Approve or dismiss some items (selected ids) or every waiting one. Each stands alone, so one failure can't lose the rest."""
    if message.approval_status != "pending":
        raise ValueError("These changes have already been dealt with.")
    action, items = _items(message)
    chosen = set(selected) if selected else {item["id"] for item in items if item["status"] in {"pending", "failed"}}
    for item in items:
        if item["id"] not in chosen or item["status"] not in OPEN:
            continue
        if not approved:
            item["status"] = "dismissed"
            continue
        if item["status"] == "needs_info" or not item.get("action"):
            continue
        try:
            item["note"] = await _apply(session, item, message.speaker)
            item["status"], item["error"] = "approved", ""
        except Exception as exc:
            session.rollback()
            log.warning("Update item %s failed (%s)", item.get("type"), type(exc).__name__)
            item["status"] = "failed"
            item["error"] = str(exc)[:200] if isinstance(exc, (ValueError, RuntimeError)) else "Couldn't save this one."
    message = session.get(TeamChatMessage, message.id)
    message.approval_action = json.dumps(action, ensure_ascii=False)
    if not any(item["status"] in OPEN for item in items):
        message.approval_status = "done"
    session.add(message)
    session.commit()
    session.refresh(message)
    return message
