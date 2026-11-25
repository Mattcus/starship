"""The crew's daily rhythm: a morning and evening look at the records, plus one surprise look in between.

In each round every member looks through their own lens and decides alone
whether there's something worth saying. Nobody speaks unless they have
something. One voice lands in that member's private chat; two or more become a
short Main Chat huddle where they can react to each other. The surprise round
lands at a different random time each day, leans towards ideas rather than
logistics, and waits if Marcus is in the middle of something on his calendar.
"""
from __future__ import annotations

import json
import logging
import random
import re
from datetime import date, datetime, time, timedelta, timezone

from sqlmodel import Session, select

from . import ai, crew_life, crew_moments, proactive, tools
from .models import CalendarEvent, ChatMessage, CheckInFeedback, CrewMember, Nudge, ProactiveReview, TeamChatMessage

log = logging.getLogger(__name__)

MORNING = (time(8, 0), time(11, 30))
EVENING = (time(18, 30), time(21, 30))
SURPRISE_RANGE = (time(11, 30), time(18, 0))  # the surprise round lands somewhere in here
NO_REPEAT_DAYS = 4

LENSES = {
    "production": "planning and focus: what to prep for, deadlines, how to use the next stretch of time well, what to cut",
    "publicity": "publicity and marketing: things worth sharing, showcases, press, release timing, people worth reaching out to",
    "wellbeing": "wellbeing, money and career fit: capacity and rest, income, whether new opportunities suit him, a heavy week ahead",
}
MOODS = {
    "morning": "This is the morning look. Lean practical: what today and the next few days need, anything to prep for.",
    "evening": "This is the evening look. Lean reflective: what moved today, what tomorrow holds, anything to set up tonight.",
    "surprise": ("This is an unscheduled look in the middle of the day. Lean towards ideas: a creative angle, an opportunity worth a look, "
                 "a person worth reconnecting with, a better way to use a gap. Only say something if it's genuinely worth his attention."),
}


def surprise_time(day: date) -> time:
    """A different random time each day, fixed for that day so a restart doesn't move it."""
    rng = random.Random(f"starship-surprise-{day.isoformat()}")
    start = SURPRISE_RANGE[0].hour * 60 + SURPRISE_RANGE[0].minute
    end = SURPRISE_RANGE[1].hour * 60 + SURPRISE_RANGE[1].minute
    minute = rng.randint(start, end)
    return time(minute // 60, minute % 60)


def due_round(session: Session, local_now: datetime) -> str | None:
    """Which round, if any, should run now and hasn't yet today."""
    today, clock = local_now.date(), local_now.time()
    for name, (start, end) in (("morning", MORNING), ("evening", EVENING)):
        if start <= clock < end and not _ran(session, today, name):
            return name
    if surprise_time(today) <= clock < EVENING[0] and not _ran(session, today, "surprise"):
        if _busy(session, local_now.astimezone(timezone.utc)) or _recent_crew_message(session, local_now.astimezone(timezone.utc)):
            return None  # wait until he's free; it'll try again on the next tick
        return "surprise"
    return None


def _key(day: date, name: str) -> str:
    return f"round-{day.isoformat()}-{name}"


def _ran(session: Session, day: date, name: str) -> bool:
    return session.exec(select(ProactiveReview).where(ProactiveReview.source_key == _key(day, name))).first() is not None


def _busy(session: Session, now: datetime) -> bool:
    return session.exec(select(CalendarEvent).where(CalendarEvent.start_at <= now, CalendarEvent.end_at > now,
                                                    CalendarEvent.all_day.is_(False))).first() is not None


def _recent_crew_message(session: Session, now: datetime) -> bool:
    return session.exec(select(Nudge).where(Nudge.created_at >= now - crew_moments.SPACING,
                                            Nudge.kind.in_(["crew_review", "follow_up", "huddle"]))).first() is not None


def recently_said(session: Session, days: int = NO_REPEAT_DAYS) -> list[str]:
    since = datetime.now(timezone.utc) - timedelta(days=days)
    rows = session.exec(select(Nudge).where(Nudge.created_at >= since, Nudge.kind.in_(["crew_review", "follow_up", "huddle"]))
                        .order_by(Nudge.created_at.desc()).limit(12)).all()
    return [f"{row.created_at:%a} — {row.message[:110]}" for row in rows[:8]]


def less_of(session: Session) -> list[str]:
    rows = session.exec(select(CheckInFeedback).order_by(CheckInFeedback.created_at.desc()).limit(10)).all()
    return [f"{row.member_name}: {row.excerpt}" for row in rows]


STOP = {"the", "and", "for", "you", "your", "that", "this", "with", "are", "was", "but", "have", "has", "just", "it's", "its", "our",
        "we", "so", "to", "of", "a", "in", "on", "is", "it", "be", "if", "at", "or", "an", "as", "now", "can", "would", "could", "might",
        "i'd", "i'm", "let's", "worth", "maybe", "today", "week", "this", "some", "into", "from", "while", "since", "don't", "only"}


def _gist(text: str) -> set[str]:
    return {word for word in re.findall(r"[a-z0-9']+", text.casefold()) if len(word) > 2 and word not in STOP}


def repeats(text: str, earlier: list[str], threshold: float = 0.35) -> bool:
    """Too close to something already said, whatever the model thinks."""
    mine = _gist(text)
    for other in earlier:
        theirs = _gist(other)
        if mine and theirs and len(mine & theirs) / min(len(mine), len(theirs)) >= threshold:
            return True
    return False


def _parse(text: str) -> dict | None:
    return proactive._parse_review(text)


async def _member_take(session: Session, member: CrewMember, name: str, context: str, reasons: str, said_this_round: list[str]) -> dict | None:
    lens = LENSES.get(crew_moments.lane_of(member), f"your own remit as {member.role}")
    others = "; ".join(f"{other.name} covers {LENSES.get(crew_moments.lane_of(other), other.role)}"
                       for other in tools.list_crew(session) if other.id != member.id and other.active)
    already = "\n".join(said_this_round) or "- Nobody yet."
    recent = "\n".join(f"- {line}" for line in recently_said(session)) or "- Nothing recently."
    dislikes = "\n".join(f"- {line}" for line in less_of(session)) or "- Nothing yet."
    system = f"""You are {member.name}, {member.role}, on Marcus's crew. Personality: {member.personality or 'warm and practical'}.
{MOODS[name]}
Look at the records below only through your lens: {lens}.
Your teammates have their own lanes ({others}). If the thing you'd raise is really in a teammate's lane, leave it to them and stay quiet.
Decide whether there is ONE thing worth messaging Marcus about right now. If there's something useful or genuinely interesting in your lane,
say it; if there isn't, stay quiet. Ground it in the records and never invent facts, dates or tasks.
A fresh angle is welcome: something the crew haven't covered yet, or what's changed since they last said it. Don't repeat a teammate from this round.
Marcus asked for less of these, so avoid anything like them:
{dislikes}
Already said by the crew recently:
{recent}
Said by teammates in this round:
{already}
How you work: {crew_life.voice_guidance(member, tools.list_crew(session))}
If you speak: one to three sentences, conversational, to Marcus as "you". No sign-off, no lists.
Return only JSON: {{"should_message": true or false, "message": "...", "topic": "two to four words"}}

THINGS THAT CAME UP IN THE RECORDS:
{reasons or '- Nothing in particular.'}

{crew_life.goals_context(session)}

{context}"""
    try:
        completion = await ai.complete(member, [{"role": "system", "content": system},
                                                {"role": "user", "content": "Anything worth saying right now?"}], tool_schemas=[])
    except Exception as exc:
        log.warning("%s round: %s couldn't think (%s)", name, member.name, type(exc).__name__)
        return None
    parsed = _parse(completion.text)
    if not parsed or parsed.get("should_message") is not True or not str(parsed.get("message") or "").strip():
        return None
    message = crew_life.clean_reply(str(parsed["message"]).strip()[:700], member.name)
    recent_messages = [row.message for row in session.exec(select(Nudge).where(
        Nudge.created_at >= datetime.now(timezone.utc) - timedelta(days=NO_REPEAT_DAYS), Nudge.kind.in_(["crew_review", "follow_up", "huddle"]))).all()]
    if repeats(message, [line.split(": ", 1)[-1] for line in said_this_round] + recent_messages + _recent_huddle_lines(session)):
        log.info("%s round: %s's point was already made; staying quiet", name, member.name)
        return None
    return {"member": member, "message": message,
            "topic": str(parsed.get("topic") or "a thought").strip()[:60]}


def _recent_huddle_lines(session: Session) -> list[str]:
    since = datetime.now(timezone.utc) - timedelta(days=NO_REPEAT_DAYS)
    return [row.content for row in session.exec(select(TeamChatMessage).where(TeamChatMessage.kind == "huddle", TeamChatMessage.created_at >= since)).all()]


async def _reactions(session: Session, takes: list[dict], crew: list[CrewMember]) -> list[tuple[CrewMember, str]]:
    """One cheap extra pass: a couple of short replies between teammates (agreeing, pushing back, a bit of banter)."""
    lines = "\n".join(f"{take['member'].name}: {take['message']}" for take in takes)
    roster = "\n".join(f"- {member.name} ({member.role}): {member.personality or 'warm'}" for member in crew)
    system = f"""These crew members just posted to Marcus in their shared Main Chat:
{lines}

The crew:
{roster}
Write one or two short replies between teammates, like colleagues in a group chat: agreeing and adding a small point, gently
disagreeing, or a friendly bit of banter. Each reply under 25 words, from a crew member reacting to someone else's point, never to themselves.
Don't add new facts, dates or tasks. Example: {{"replies": [{{"speaker": "Maya", "text": "Agree with Eleanor. And keep the evening free after, you've earned it."}}]}}
Return an empty list only if a reply would feel forced.
Return only JSON: {{"replies": [{{"speaker": "Name", "text": "..."}}]}}"""
    try:
        completion = await ai.complete(takes[0]["member"], [{"role": "system", "content": system},
                                                            {"role": "user", "content": "Any replies?"}], tool_schemas=[])
        parsed = _parse(completion.text) or {}
    except Exception as exc:
        log.warning("Huddle replies skipped (%s)", type(exc).__name__)
        return []
    by_name = {member.name.casefold(): member for member in crew}
    replies = []
    for row in (parsed.get("replies") or [])[:2]:
        member = by_name.get(str(row.get("speaker", "")).strip().casefold()) if isinstance(row, dict) else None
        text = str(row.get("text") or "").strip() if isinstance(row, dict) else ""
        if member and text and len(text) <= 240:
            replies.append((member, crew_life.clean_reply(text, member.name)))
    return replies


async def run_round(session: Session, name: str, local_now: datetime, budget: int) -> list[Nudge]:
    """Each member decides alone; one voice goes private, several become a huddle."""
    today = local_now.date()
    session.add(ProactiveReview(source_key=_key(today, name), crew_member_id=0, result="started", created_at=datetime.now(timezone.utc)))
    session.commit()
    crew = [member for member in session.exec(select(CrewMember).where(CrewMember.active.is_(True)).order_by(CrewMember.id)).all()]
    weekly_day = today.weekday() == 0 and name == "morning"
    members = [member for member in crew if (member.check_in_frequency or "daily").strip().lower() == "daily"
               or ((member.check_in_frequency or "").strip().lower() == "weekly" and weekly_day)]
    if budget <= 0 or not members:
        return []
    random.Random(f"{today}-{name}").shuffle(members)  # who goes first changes, so it doesn't always feel the same
    context = proactive._review_context(session)
    reasons = crew_moments.reasons(session, today)
    try:
        from . import suggestions
        ideas = suggestions.build(session)
    except Exception:
        log.exception("Suggestions weren't available for this round")
        ideas = []
    takes: list[dict] = []
    for member in members:
        lane = crew_moments.lane_of(member)
        mine = "\n".join(f"- {reason.facts}" for reason in reasons if reason.lane == lane or (reason.owner or "").casefold() == member.name.casefold())
        if lane == "production" and ideas:
            mine += "\n" + "\n".join(f"- Starship suggests: {item['title']} {item['body']}" for item in ideas[:3])
        take = await _member_take(session, member, name, context, mine, [f"- {item['member'].name}: {item['message']}" for item in takes])
        if take:
            takes.append(take)
    created: list[Nudge] = []
    if not takes:
        _finish(session, today, name, "quiet")
        return created
    kind_label = "idea" if name == "surprise" else "check_in"
    if len(takes) == 1:
        take = takes[0]
        nudge = Nudge(title=f"{take['member'].name}: {take['topic']}"[:160], message=take["message"], kind="crew_review",
                      crew_member_id=take["member"].id, source_key=f"{_key(today, name)}-{take['member'].id}")
        session.add(nudge)
        crew_life.post_crew_message(session, take["member"], take["message"], kind=kind_label)
        created.append(nudge)
    else:
        for take in takes:
            session.add(TeamChatMessage(role="assistant", speaker=take["member"].name, content=take["message"], kind="huddle",
                                        provider="ollama", model_name=f"{take['member'].name} · {name} huddle"))
        session.commit()
        for member, text in await _reactions(session, takes, crew):
            session.add(TeamChatMessage(role="assistant", speaker=member.name, content=text, kind="huddle",
                                        provider="ollama", model_name=f"{member.name} · huddle reply"))
        names = [take["member"].name for take in takes]
        nudge = Nudge(title=f"{', '.join(names[:-1])} and {names[-1]} have a few things", kind="huddle",
                      message=" · ".join(f"{take['member'].name}: {take['message'][:120]}" for take in takes)[:900],
                      source_key=_key(today, name) + "-huddle")
        session.add(nudge)
        created.append(nudge)
    _mark_raised(session, takes, reasons)
    _finish(session, today, name, f"{len(takes)} spoke")
    for nudge in created:
        session.refresh(nudge)
    return created


def _mark_raised(session: Session, takes: list[dict], reasons: list) -> None:
    """A member who spoke has covered their lane's reasons, so the single-reason check-ins don't repeat them."""
    lanes = {crew_moments.lane_of(take["member"]) for take in takes}
    for reason in reasons:
        if reason.lane in lanes:
            key = f"moment-{reason.key}"
            if session.exec(select(ProactiveReview).where(ProactiveReview.source_key == key)).first() is None:
                session.add(ProactiveReview(source_key=key, crew_member_id=0, result="covered_by_round", created_at=datetime.now(timezone.utc)))


def _finish(session: Session, day: date, name: str, result: str) -> None:
    row = session.exec(select(ProactiveReview).where(ProactiveReview.source_key == _key(day, name))).first()
    if row:
        row.result = result
        session.add(row)
    session.commit()


def record_less(session: Session, member_name: str, text: str) -> CheckInFeedback:
    row = CheckInFeedback(member_name=member_name[:80], excerpt=" ".join(text.split())[:200])
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


URGENT_WEIGHT = 60  # between rounds, only things that can't wait get their own message
