"""What makes the crew feel like a working team: their own threads, recent work,
shared goals and accountability context, and relevant memory recall."""
import re
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlmodel import Session, select

from .models import (ChatMessage, ChatThread, Commitment, CrewMember, Goal, Invoice, Memory, Nudge, Opportunity,
                     Project, ReceivedIncome, TeamChatMessage)

_STOPWORDS = {
    "the", "and", "for", "you", "with", "that", "this", "have", "what", "are", "can", "about", "from", "your", "will",
    "would", "could", "should", "there", "their", "they", "them", "then", "than", "into", "just", "like", "want",
    "need", "how", "when", "where", "which", "who", "why", "was", "were", "been", "being", "also", "some", "any",
    "our", "out", "get", "got", "let", "lets", "please", "thanks", "today", "tomorrow", "week", "now", "maybe",
}


def local_today(session: Session) -> date:
    from .notifications import settings_for
    try:
        return datetime.now(ZoneInfo(settings_for(session).timezone)).date()
    except Exception:
        return datetime.now(timezone.utc).date()


def date_strip(session: Session, days: int = 21) -> str:
    """The next few weeks as weekday-date pairs, so weekdays are looked up rather than guessed."""
    today = local_today(session)
    return ", ".join(f"{day:%a %d %b}" for day in (today + timedelta(days=offset) for offset in range(days)))


def thread_for(session: Session, member: CrewMember) -> ChatThread:
    thread = session.exec(select(ChatThread).where(ChatThread.member_id == member.id)).first()
    if thread is None:
        thread = ChatThread(member_id=member.id or 0, title=f"Chat with {member.name}")
        session.add(thread)
        session.flush()
    return thread


def post_crew_message(session: Session, member: CrewMember, content: str, kind: str = "check_in") -> ChatMessage:
    """A crew member starts or continues a conversation in their own tab."""
    thread = thread_for(session, member)
    message = ChatMessage(thread_id=thread.id or 0, role="assistant", content=content.strip(), kind=kind,
                          provider="starship", model_name=f"{member.name} · {kind.replace('_', ' ')}")
    thread.updated_at = datetime.now(timezone.utc)
    session.add(thread)
    session.add(message)
    session.flush()
    return message


def _keywords(text: str) -> set[str]:
    return {word for word in re.findall(r"[a-z0-9']{3,}", text.casefold()) if word not in _STOPWORDS}


def relevant_memories(session: Session, text: str, limit: int = 12) -> list[Memory]:
    """Saved memories ranked by overlap with the current message, then importance."""
    words = _keywords(text)
    rows = list(session.exec(select(Memory).where(Memory.category != "project_state")).all())

    def score(memory: Memory) -> float:
        overlap = len(words & _keywords(memory.content))
        return overlap * 3 + memory.importance

    ranked = sorted(rows, key=lambda memory: (score(memory), memory.updated_at), reverse=True)
    if words:
        matching = [memory for memory in ranked if words & _keywords(memory.content)]
        ranked = matching + [memory for memory in ranked if memory not in matching and memory.importance >= 3]
    return ranked[:limit]


def relevant_history(session: Session, text: str, exclude_ids: set[int] | None = None, limit: int = 4) -> list[str]:
    """Older conversation snippets that share topic words with the current message."""
    words = _keywords(text)
    if len(words) < 2:
        return []
    exclude_ids = exclude_ids or set()
    candidates = []
    for word in sorted(words, key=len, reverse=True)[:4]:
        pattern = f"%{word}%"
        for row in session.exec(select(ChatMessage).where(ChatMessage.content.ilike(pattern)).order_by(ChatMessage.id.desc()).limit(20)).all():
            if row.id not in exclude_ids:
                candidates.append((row.created_at, "You" if row.role == "user" else "Crew", row.content))
        for row in session.exec(select(TeamChatMessage).where(TeamChatMessage.content.ilike(pattern)).order_by(TeamChatMessage.id.desc()).limit(20)).all():
            candidates.append((row.created_at, row.speaker, row.content))
    scored = {}
    for created, speaker, content in candidates:
        overlap = len(words & _keywords(content))
        if overlap >= 2:
            scored[content[:300]] = (overlap, created, speaker)
    best = sorted(scored.items(), key=lambda item: (item[1][0], item[1][1]), reverse=True)[:limit]
    return [f"- {created:%d %b %Y} {speaker}: {content}" for content, (_, created, speaker) in best]


def member_recent_work(session: Session, member: CrewMember) -> str:
    """A short log of what this crew member has been doing in the background."""
    since = datetime.now(timezone.utc) - timedelta(days=14)
    lines = []
    for nudge in session.exec(select(Nudge).where(Nudge.crew_member_id == member.id, Nudge.created_at >= since,
                                                  Nudge.kind != "crew_chat").order_by(Nudge.created_at.desc()).limit(4)).all():
        lines.append(f"- {nudge.created_at:%a %d %b}: you checked in — {nudge.title.removeprefix(member.name + ': ')}")
    for item in session.exec(select(Opportunity).where(Opportunity.recommended_by == member.name, Opportunity.first_seen_at >= since)
                             .order_by(Opportunity.first_seen_at.desc()).limit(4)).all():
        lines.append(f"- you assessed '{item.title}' (fit {item.opportunity_fit_score if item.opportunity_fit_score is not None else 'n/a'}/100, stage {item.pipeline_stage})")
    for commitment in session.exec(select(Commitment).where(Commitment.crew_member_id == member.id, Commitment.status == "open")
                                   .order_by(Commitment.for_date).limit(4)).all():
        lines.append(f"- you are holding Marcus to: '{commitment.title}' for {commitment.for_date.isoformat()}")
    return "\n".join(lines) or "- Nothing logged in the last two weeks."


def _path_line(session: Session) -> str:
    from . import path
    line = path.brief(session)
    return f"\n{line}" if line else ""


def goals_context(session: Session) -> str:
    """Goals, today's commitments and money position: why the work matters."""
    today = local_today(session)
    goals = list(session.exec(select(Goal).where(Goal.status == "active")).all())
    projects = list(session.exec(select(Project)).all())
    goal_lines = []
    for goal in goals:
        linked = [p.title for p in projects if p.goal_id == goal.id and p.status not in {"done", "archived"}]
        measure = ""
        if goal.target_value is not None:
            measure = f"; {goal.metric_label or 'progress'} {goal.current_value or 0:g}/{goal.target_value:g}"
        goal_lines.append(f"- {goal.title} (goal id {goal.id}, {goal.area}{', by ' + goal.target_date.isoformat() if goal.target_date else ''}{measure})"
                          + (f". Why: {goal.why[:200]}" if goal.why else "")
                          + (f". Projects: {', '.join(linked)}" if linked else ". No projects linked yet."))
    commitments = list(session.exec(select(Commitment).where(Commitment.for_date >= today - timedelta(days=3))
                                    .order_by(Commitment.for_date)).all())
    commitment_lines = [f"- [{c.status}] {c.title} (for {'today' if c.for_date == today else c.for_date.isoformat()}, commitment id {c.id})" for c in commitments]
    month_start = today.replace(day=1)
    received = sum(row.amount_cents for row in session.exec(select(ReceivedIncome).where(ReceivedIncome.received_on >= month_start)).all())
    outstanding = list(session.exec(select(Invoice).where(Invoice.status == "sent")).all())
    overdue = [inv for inv in outstanding if inv.due_on and inv.due_on < today]
    money = (f"Received this month ${received / 100:,.2f}; outstanding invoices {len(outstanding)} "
             f"(${sum(inv.amount_cents for inv in outstanding) / 100:,.2f}), overdue {len(overdue)}.")
    return ("GOALS (what the work is for):\n" + ("\n".join(goal_lines) or "- No goals recorded yet. If it fits the conversation, help Marcus name one.")
            + "\nRECENT COMMITMENTS:\n" + ("\n".join(commitment_lines) or "- None recorded.")
            + "\nMONEY: " + money + _path_line(session))


GROUND_RULES = (
    "GROUND RULES (these matter more than anything else here):\n"
    "1. Facts come only from the Starship records and this conversation. Use project and people names exactly as recorded. "
    "Never guess Marcus's role in a project (composer, actor, developer) or what an event belongs to; if the records and "
    "conversation don't settle it, ask one short question.\n"
    "2. Follow the conversation. Words like 'this', 'that' or 'tonight' refer to what was just discussed.\n"
    "3. If Marcus's message could mean two opposite things, ask which he means before acting on it.\n"
    "4. You can only change Starship by calling one of your tools, which creates an approval card. Never say you created, "
    "added, moved, removed, saved, noted or scheduled anything otherwise. If no tool does what he asks (for example sending "
    "an email or applying for him), say so plainly and tell him where in Starship to do it.\n"
    "5. Use the day counts given with deadlines and the DATES list for weekdays; never work out a weekday or a distance yourself.\n"
    "6. Talk to Marcus as 'you', never as 'Marcus' or 'he'. Don't start your reply with your own name."
)


_UNBACKED_ACTION = re.compile(
    r"\bI(?:'ve|’ve| have)?\s+(?:just\s+|now\s+|already\s+|also\s+)?(?:created|added|removed|deleted|moved|saved|updated|"
    r"scheduled|recorded|logged|noted|marked|excluded|archived|booked|set up)\b", re.I)


async def keep_reply_honest(member: CrewMember, conversation: list[dict], text: str) -> str:
    """A text-only reply cannot have changed anything. If it claims it did, ask for one rewrite."""
    if not _UNBACKED_ACTION.search(text):
        return text
    from . import ai
    correction = ("Your draft says you changed something in Starship, but no tool was called this turn, so nothing changed. "
                  "Rewrite the reply without claiming any change. If a change is needed, say what you'd propose and ask Marcus "
                  "to confirm. Keep everything else that was useful. Reply with the rewritten message only.")
    try:
        retry = await ai.complete(member, conversation + [{"role": "assistant", "content": text},
                                                          {"role": "user", "content": correction}], tool_schemas=[])
        rewritten = retry.text.strip()
    except Exception:
        rewritten = ""
    if rewritten and not _UNBACKED_ACTION.search(rewritten):
        return rewritten
    return text + "\n\n_Nothing has been changed in Starship yet; ask me to propose it if you want it saved._"


def clean_reply(text: str, speaker: str) -> str:
    """Remove the formatting debris small models leave at the start of a turn."""
    text = text.strip()
    text = re.sub(rf"^(?:\*\*)?{re.escape(speaker)}(?:\*\*)?(?:\s*[:—–-]\s*(?:\*\*)?\s*|\s*\n+)", "", text, flags=re.I)
    first_line = text.split("\n", 1)[0]
    if text.startswith("**") and first_line.count("**") % 2 == 1:
        text = text[2:].lstrip()
    return text.strip()


def voice_guidance(member: CrewMember, crew: list[CrewMember]) -> str:
    others = ", ".join(f"{other.name} ({other.role})" for other in crew if other.id != member.id and other.active)
    return (
        f"You are a real working member of Marcus's small crew, not a generic assistant. Your teammates are {others or 'not set up yet'}. "
        "You work in the background between conversations (reviewing opportunities, watching deadlines, checking in) and you can mention that work naturally. "
        f"Speak in first person in {member.name}'s own voice and stay within your remit; hand off things that belong to a teammate by naming them. "
        "Talk to Marcus directly as 'you'; never refer to him in the third person. "
        "Be direct and human: short paragraphs, one clear suggestion, and at most one question back. "
        "Hold Marcus to what he commits to, kindly but honestly, and connect the work to his goals when it helps. "
        "If a conversation needs a teammate's expertise, offer to bring them into Main Chat with the bring_in_crew tool rather than answering for them."
    )
