"""When a crew member has a real reason to speak up, and what they say.

Check-ins used to arrive from everyone at once, twice a day, whether or not
anything had happened. Now each member has a reason drawn from the records
(a mission due tomorrow, a quest just finished, an opportunity about to close)
and their own time of day, and the crew never pile on within a couple of hours.
No reason means no message.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

from sqlmodel import Session, select

from . import ai, crew_life, tools
from .models import ChatMessage, CrewMember, Nudge, Opportunity, ProactiveReview, Project, ProjectTask, ReceivedIncome

log = logging.getLogger(__name__)

FIRST_HOUR, LAST_HOUR = 9, 21  # check-ins happen between these local hours
SPACING = timedelta(hours=2)    # never two crew check-ins closer than this
LANES = {
    "production": r"product|execut|director|planning|manager of work|schedul",
    "publicity": r"public|market|press|promot",
    "wellbeing": r"wellbeing|well-being|career|advis|coach|money|financ|health",
}


@dataclass
class Reason:
    key: str
    lane: str
    title: str
    facts: str
    fallback: str
    owner: str = ""                      # a member's name, when someone in particular owns it
    mission: dict | None = None          # a suggested mission: {project_id, title, due_date}
    weight: int = 0                      # higher goes first
    extra: dict = field(default_factory=dict)


def lane_of(member: CrewMember) -> str:
    text = f"{member.role} {member.description}".casefold()
    return next((lane for lane, pattern in LANES.items() if re.search(pattern, text)), "")


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _day(value: date, today: date) -> str:
    days = (value - today).days
    return "today" if days == 0 else "tomorrow" if days == 1 else f"in {days} days" if days > 0 else f"{-days} day{'s' if days != -1 else ''} ago"


def reasons(session: Session, today: date) -> list[Reason]:
    """Everything in the records right now that's worth a word from someone."""
    found: list[Reason] = []
    quests = {quest.id: quest for quest in session.exec(select(Project)).all()}
    live = {qid: quest for qid, quest in quests.items() if quest.status not in {"done", "archived"}}
    missions = session.exec(select(ProjectTask).where(ProjectTask.status != "done")).all()
    week = today.strftime("%G-W%V")

    for task in missions:
        quest = live.get(task.project_id)
        if quest is None or task.due_date is None:
            continue
        where = f"“{task.title}” in {quest.title}"
        if task.kind == "fixed" and 0 <= (task.due_date - today).days <= 1:
            at = f" at {task.start_time}" if task.start_time else ""
            found.append(Reason(f"booked-{task.id}-{task.due_date}", "production", f"{task.title} {_day(task.due_date, today)}",
                                f"{where} is booked {_day(task.due_date, today)}{at}.",
                                f"Heads up: {task.title} is {_day(task.due_date, today)}{at}. Anything you need to sort before then?", weight=60))
        elif task.kind != "fixed" and 0 <= (task.due_date - today).days <= 1:
            found.append(Reason(f"due-{task.id}-{task.due_date}", "production", f"{task.title} is due {_day(task.due_date, today)}",
                                f"{where} is due {_day(task.due_date, today)} and is {task.status.replace('_', ' ')}.",
                                f"{task.title} is due {_day(task.due_date, today)}. How's it looking? If the date needs to move, tell me and I'll move it.", weight=70))
        elif task.kind != "fixed" and (today - task.due_date).days >= 1:
            found.append(Reason(f"overdue-{task.id}-{week}", "production", f"{task.title} is overdue",
                                f"{where} was due {_day(task.due_date, today)} and is still {task.status.replace('_', ' ')}.",
                                f"{task.title} slipped past its date ({task.due_date:%a %d %b}). Want to give it a new one, or is it done?", weight=50))

    for quest in live.values():
        if quest.deadline and 0 <= (quest.deadline - today).days <= 2:
            found.append(Reason(f"quest-deadline-{quest.id}-{quest.deadline}", "production", f"{quest.title} deadline {_day(quest.deadline, today)}",
                                f"The quest {quest.title} has its deadline {_day(quest.deadline, today)} and is {quest.progress}% through its missions.",
                                f"{quest.title} is due {_day(quest.deadline, today)}. What's left, and can I help clear it?", weight=65))
        if quest.quest_active:
            touched = max([_aware(quest.updated_at)] + [_aware(task.updated_at) for task in missions if task.project_id == quest.id])
            if datetime.now(timezone.utc) - touched > timedelta(days=7):
                found.append(Reason(f"quiet-{quest.id}-{week}", "production", f"{quest.title} has gone quiet",
                                    f"{quest.title} is an active quest but nothing on it has moved for {(datetime.now(timezone.utc) - touched).days} days.",
                                    f"Nothing's moved on {quest.title} for a while. Still active, or should we park it for now?", weight=20))

    recent = datetime.now(timezone.utc) - timedelta(days=3)
    for quest in quests.values():
        if quest.status == "done" and _aware(quest.updated_at) >= recent and quest.category != "Opportunity":
            parent = live.get(quest.parent_id) if quest.parent_id else None
            mission = {"project_id": parent.id, "title": f"Share that {quest.title} is finished", "due_date": (today + timedelta(days=7)).isoformat()} if parent else None
            found.append(Reason(f"finished-{quest.id}", "publicity", f"{quest.title} is finished",
                                f"Marcus just finished the quest {quest.title}" + (f", part of {parent.title}" if parent else "") + ".",
                                f"Congratulations on finishing {quest.title}! Worth a short post or a note to the people involved while it's fresh?",
                                mission=mission, weight=55))

    for item in session.exec(select(Opportunity).where(Opportunity.pipeline_stage == "interested", Opportunity.task_id.is_(None))).all():
        if item.deadline and 0 <= (item.deadline - today).days <= 7:
            found.append(Reason(f"closing-{item.id}-{item.deadline}", "wellbeing", f"{item.title} closes {_day(item.deadline, today)}",
                                f"Marcus marked the opportunity {item.title} as interested. It closes {_day(item.deadline, today)} ({item.deadline:%a %d %b}) and isn't a mission yet.",
                                f"{item.title} closes {_day(item.deadline, today)}. You said you were interested; want to make it a mission, or let it go?",
                                owner=item.recommended_by or "", weight=45, extra={"activate": {"opportunity_id": item.id, "title": item.title}}))

    for receipt in session.exec(select(ReceivedIncome).where(ReceivedIncome.received_on >= today - timedelta(days=2))).all():
        quest = quests.get(receipt.project_id)
        found.append(Reason(f"paid-{receipt.id}", "wellbeing", "Money in",
                            f"${receipt.amount_cents / 100:,.2f} arrived for {quest.title if quest else 'a quest'} on {receipt.received_on:%a %d %b}.",
                            f"${receipt.amount_cents / 100:,.0f} in for {quest.title if quest else 'your work'}. Nice. That's showing in your tally now.", weight=30))

    due_soon = [task for task in missions if task.due_date and task.kind != "fixed" and 0 <= (task.due_date - today).days <= 3 and task.project_id in live]
    if len(due_soon) >= 4:
        found.append(Reason(f"crunch-{today}", "wellbeing", "A full few days",
                            f"{len(due_soon)} missions are due in the next three days: " + "; ".join(task.title for task in due_soon[:6]) + ".",
                            f"You've got {len(due_soon)} missions due in the next three days. Is that doable, or should something move?", weight=40))
    return sorted(found, key=lambda reason: -reason.weight)


def _owner(reason: Reason, members: list[CrewMember]) -> CrewMember | None:
    named = next((member for member in members if reason.owner and member.name.casefold() == reason.owner.casefold()), None)
    return named or next((member for member in members if lane_of(member) == reason.lane), None) or (members[0] if members else None)


def _window_opens(member: CrewMember, members: list[CrewMember]) -> int:
    """Each member has their own part of the day, so they don't all speak at once."""
    position = next((index for index, item in enumerate(members) if item.id == member.id), 0)
    return FIRST_HOUR + round(position * (LAST_HOUR - FIRST_HOUR - 2) / max(len(members), 1))


def _spoke_since(session: Session, member: CrewMember | None, since: datetime) -> bool:
    kinds = {"check_in", "follow_up"}
    rows = session.exec(select(Nudge).where(Nudge.created_at >= since, Nudge.kind.in_(["crew_review", "follow_up", "huddle"]),
                                            *([Nudge.crew_member_id == member.id] if member else []))).all()
    return bool(rows) or (member is None and bool(session.exec(select(ChatMessage).where(ChatMessage.created_at >= since, ChatMessage.kind.in_(list(kinds)))).first()))


def next_check_in(session: Session, members: list[CrewMember], local_now: datetime, min_weight: int = 0) -> tuple[CrewMember, Reason] | None:
    """The one check-in due now, if any: a member whose time it is, with a reason nobody has raised yet."""
    if not (FIRST_HOUR <= local_now.hour < LAST_HOUR):
        return None
    members = sorted([member for member in members if member.active], key=lambda member: member.id or 0)
    now = local_now.astimezone(timezone.utc)
    if _spoke_since(session, None, now - SPACING):
        return None
    today = local_now.date()
    start_of_day = local_now.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    start_of_week = (local_now - timedelta(days=local_now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    for reason in reasons(session, today):
        if reason.weight < min_weight:
            continue
        key = f"moment-{reason.key}"
        if session.exec(select(ProactiveReview).where(ProactiveReview.source_key == key)).first() is not None:
            continue
        member = _owner(reason, members)
        if member is None:
            continue
        frequency = (member.check_in_frequency or "daily").strip().lower()
        if frequency not in {"daily", "weekly"} or local_now.hour < _window_opens(member, members):
            continue
        if _spoke_since(session, member, start_of_day if frequency == "daily" else start_of_week):
            continue
        return member, reason
    return None


async def check_in(session: Session, member: CrewMember, reason: Reason) -> Nudge | None:
    """Say the one thing, in the member's own voice, with a suggested mission attached when there is one."""
    key = f"moment-{reason.key}"
    if session.exec(select(ProactiveReview).where(ProactiveReview.source_key == key)).first() is not None:
        return None
    system = f"""You are {member.name}, {member.role}, on Marcus's crew. Personality: {member.personality or 'warm and practical'}.
You're messaging Marcus in your private chat because something came up:
{reason.facts}
Write one short message (one to three sentences) like a real teammate would: say what you noticed and ask or offer one thing.
Use only the facts above. Don't list other projects, don't mention commitments, don't sign off.
How you work: {crew_life.voice_guidance(member, tools.list_crew(session))}
Return only JSON: {{"should_message": true or false, "message": "..."}}. Choose false only if the facts clearly don't need saying."""
    message, result = reason.fallback, "fallback_message"
    try:
        completion = await ai.complete(member, [{"role": "system", "content": system},
                                                {"role": "user", "content": "Write the message."}], tool_schemas=[])
        text = completion.text.strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[-1].rsplit("```", 1)[0]
        start, end = text.find("{"), text.rfind("}")
        parsed = json.loads(text[start:end + 1]) if start >= 0 and end > start else None
        if isinstance(parsed, dict) and parsed.get("should_message") is False:
            message, result = "", "no_message"
        elif isinstance(parsed, dict) and str(parsed.get("message") or "").strip():
            message, result = crew_life.clean_reply(str(parsed["message"]).strip()[:700], member.name), "message"
    except Exception as exc:
        log.warning("Check-in for %s fell back to plain wording (%s)", member.name, type(exc).__name__)
    nudge = None
    if message:
        nudge = Nudge(title=f"{member.name}: {reason.title}"[:160], message=message, kind="crew_review", crew_member_id=member.id, source_key=key)
        session.add(nudge)
        posted = crew_life.post_crew_message(session, member, message, kind="check_in")
        action = ({"tool": "create_project_task", "arguments": {**reason.mission, "suggested": True}} if reason.mission
                  else {"tool": "activate_opportunity", "arguments": reason.extra["activate"]} if reason.extra.get("activate") else None)
        if action:
            posted.approval_action = json.dumps(action, ensure_ascii=False)
            posted.approval_status = "pending"
            session.add(posted)
    session.add(ProactiveReview(source_key=key, crew_member_id=member.id or 0, result=result, created_at=datetime.now(timezone.utc)))
    session.commit()
    if nudge:
        session.refresh(nudge)
    return nudge
