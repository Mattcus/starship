"""Meeting scheduling and AI-facilitated crew conversations."""
import json
from datetime import datetime, timezone

from sqlmodel import Session, select

from . import ai
from .models import CrewMember, Meeting, Nudge, Project
from .notifications import utcnow


def list_meetings(session: Session) -> list[Meeting]:
    return list(session.exec(select(Meeting).order_by(Meeting.scheduled_at.desc())).all())


def create_meeting(session: Session, title: str, scheduled_at: datetime, recurrence: str, attendee_ids: list[int]) -> Meeting:
    if recurrence not in {"none", "daily", "weekly"}:
        raise ValueError("Recurrence must be none, daily, or weekly.")
    attendees = list(dict.fromkeys(int(item) for item in attendee_ids))
    if len(attendees) > 8:
        raise ValueError("A meeting can include up to 8 crew members.")
    existing = {item.id for item in session.exec(select(CrewMember).where(CrewMember.active.is_(True))).all()}
    if any(item not in existing for item in attendees):
        raise ValueError("All attendees must be active crew members.")
    meeting = Meeting(title=title.strip(), scheduled_at=scheduled_at, recurrence=recurrence,
                      attendee_ids=json.dumps(attendees))
    session.add(meeting)
    session.commit()
    session.refresh(meeting)
    return meeting


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


async def run_meeting(session: Session, meeting: Meeting, *, scheduled: bool = False) -> Meeting:
    """Invite attendees to review the current project state, then save transcript and summary."""
    all_crew = list(session.exec(select(CrewMember).where(CrewMember.active.is_(True)).order_by(CrewMember.id)).all())
    try:
        requested = {int(value) for value in json.loads(meeting.attendee_ids or "[]")}
    except (TypeError, ValueError, json.JSONDecodeError):
        requested = set()
    attendees = [member for member in all_crew if not requested or member.id in requested][:8]
    projects = list(session.exec(select(Project).where(Project.status.in_(["active", "blocked"]))).all())
    project_context = "\n".join(
        f"- {project.title}: {project.status}, {project.progress}% complete"
        + (f", deadline {project.deadline.isoformat()}" if project.deadline else "")
        + (f". Notes: {project.notes}" if project.notes else "")
        for project in projects
    ) or "No active or blocked projects."
    turns: list[dict] = []
    for member in attendees:
        prompt = f"""You are {member.name}, {member.role}. Personality: {member.personality or 'practical and thoughtful'}
Take part in the meeting '{meeting.title}'. Review this current project state:
{project_context}
Contribute one concise, useful update with any risks or a next action. Ground your response in the facts above. Do not invent work or claim changes were made."""
        try:
            completion = await ai.complete(member, [{"role": "system", "content": prompt},
                                                     {"role": "user", "content": "Please give your meeting update."}])
            text = completion.text.strip() or "No update provided."
            turns.append({"speaker": member.name, "role": member.role, "content": text,
                          "provider": completion.provider, "model": completion.model})
        except Exception as exc:
            turns.append({"speaker": member.name, "role": member.role,
                          "content": "I couldn't join because my AI model is unavailable.", "error": str(exc)[:250]})

    transcript_text = "\n\n".join(f"{turn['speaker']}: {turn['content']}" for turn in turns)
    summary = "No active crew members were available for this meeting."
    action_items: list[str] = []
    if turns:
        facilitator = attendees[0]
        try:
            recap = await ai.complete(facilitator, [
                {"role": "system", "content": "Summarise this crew meeting in 2-3 concise sentences. Then list concrete next actions using lines beginning with '- ACTION:'. Do not add facts or tasks not stated by the crew. If no actions were suggested, say so."},
                {"role": "user", "content": f"Meeting: {meeting.title}\n\n{transcript_text}"},
            ])
            summary = recap.text.strip() or summary
            action_items = [line.removeprefix("- ACTION:").strip() for line in summary.splitlines()
                            if line.strip().upper().startswith("- ACTION:") and line.removeprefix("- ACTION:").strip()]
            summary = "\n".join(line for line in summary.splitlines()
                                 if not line.strip().upper().startswith("- ACTION:")).strip() or summary
        except Exception:
            summary = " ".join(f"{turn['speaker']}: {turn['content']}" for turn in turns)[:1000]

    now = utcnow()
    meeting.transcript = json.dumps(turns, ensure_ascii=False)
    meeting.summary = summary
    meeting.action_items = json.dumps(action_items, ensure_ascii=False)
    meeting.last_run_at = now
    if scheduled and meeting.recurrence == "none":
        meeting.status = "completed"
    elif scheduled and meeting.recurrence in {"daily", "weekly"}:
        next_time = _as_utc(meeting.scheduled_at)
        from datetime import timedelta
        step = timedelta(days=1 if meeting.recurrence == "daily" else 7)
        while next_time <= now:
            next_time += step
        meeting.scheduled_at = next_time
    nudge = Nudge(title=f"Meeting complete: {meeting.title}",
                  message=summary[:500], kind="meeting",
                  source_key=f"meeting-{meeting.id}-{now.strftime('%Y%m%dT%H%M%S')}")
    session.add(meeting)
    session.add(nudge)
    session.commit()
    session.refresh(meeting)
    return meeting
