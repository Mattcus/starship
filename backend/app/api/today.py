"""One-request Today screen, global search and lightweight unread counts."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends
from sqlmodel import Session, select

from .. import crew_life, daily_briefings, execution, tools
from ..models import (ChatMessage, ChatThread, Commitment, Contact, CrewMember, Goal, Memory, Nudge, Opportunity, Project,
                      ProjectTask, ProposedBlock, TeamChatMessage)
from . import chat as chat_routes
from .common import require_auth, session_dep
from .progress import goal_json, money_summary

router = APIRouter(dependencies=[Depends(require_auth)])
CREW_KINDS = ("crew_review", "follow_up", "meeting")


def _pending_approvals(session: Session) -> int:
    private = session.exec(select(ChatMessage.id).where(ChatMessage.approval_status == "pending")).all()
    team = session.exec(select(TeamChatMessage.id).where(TeamChatMessage.approval_status == "pending")).all()
    plans = session.exec(select(ProposedBlock.id).where(ProposedBlock.status == "proposed", ProposedBlock.end_at >= datetime.now(timezone.utc))).all()
    return len(private) + len(team) + len(plans)


@router.get("/api/counts")
def counts(session: Session = Depends(session_dep)):
    """Badge numbers for navigation, cheap enough to poll."""
    inbox = session.exec(select(Nudge.id).where(Nudge.status == "unread", Nudge.kind != "crew_chat")).all()
    chats = chat_routes.conversations(session)
    return {"inbox_unread": len(inbox), "chat_unread": sum(row["unread"] for row in chats),
            "approvals_pending": _pending_approvals(session)}


@router.get("/api/today")
async def today(background_tasks: BackgroundTasks, session: Session = Depends(session_dep)):
    day = crew_life.local_today(session)
    briefing_row = await daily_briefings.create_daily_briefing(session, include_notes=False)
    if daily_briefings.notes_pending(briefing_row):
        background_tasks.add_task(daily_briefings.complete_pending_notes)
    briefing = daily_briefings.briefing_json(briefing_row)["content"]

    projects = list(session.exec(select(Project)).all())
    goals = [goal_json(session, goal, projects, day) for goal in session.exec(select(Goal).where(Goal.status == "active")).all()]
    grouped = tools.tasks_by_project(session)
    goal_titles = {goal["id"]: goal["title"] for goal in goals}
    active = []
    for project in sorted((p for p in projects if p.status in {"active", "blocked"}),
                          key=lambda p: ({"main": -1, "high": 0, "medium": 1, "low": 2}.get(p.priority, 1), p.deadline or datetime.max.date())):
        open_tasks = [task for task in grouped.get(project.id, []) if task.status != "done"]
        next_task = next((task for task in open_tasks if task.status == "in_progress"), None) or (open_tasks[0] if open_tasks else None)
        active.append({"id": project.id, "title": project.title, "status": project.status, "priority": project.priority,
                       "progress": project.progress, "deadline": project.deadline.isoformat() if project.deadline else None,
                       "open_tasks": len(open_tasks), "goal": goal_titles.get(project.goal_id),
                       "next_task": {"id": next_task.id, "title": next_task.title, "status": next_task.status} if next_task else None})

    commitments = session.exec(select(Commitment).where(
        (Commitment.for_date == day) | ((Commitment.for_date < day) & (Commitment.for_date >= day - timedelta(days=3)) & (Commitment.status == "open"))
    ).order_by(Commitment.for_date, Commitment.id)).all()

    since = datetime.now(timezone.utc) - timedelta(hours=48)
    members = {member.id: member for member in session.exec(select(CrewMember)).all()}
    crew_activity = [{"id": nudge.id, "kind": nudge.kind, "title": nudge.title, "message": nudge.message[:400],
                      "member_id": nudge.crew_member_id, "member": members[nudge.crew_member_id].name if nudge.crew_member_id in members else None,
                      "status": nudge.status, "created_at": nudge.created_at.isoformat()}
                     for nudge in session.exec(select(Nudge).where(Nudge.kind.in_(CREW_KINDS), Nudge.created_at >= since)
                                               .order_by(Nudge.created_at.desc()).limit(6)).all()]
    return {
        "date": day.isoformat(),
        "steps": execution.next_steps(session),
        "briefing": {"summary": briefing.get("summary", ""), "crew_notes": briefing.get("crew_notes", []),
                     "notes_pending": briefing.get("notes_pending", False)},
        "commitments": [item.model_dump(mode="json") for item in commitments],
        "goals": goals,
        "projects": active,
        "crew_activity": crew_activity,
        "money": money_summary(session),
        "counts": counts(session),
    }


@router.get("/api/search")
def search(q: str, session: Session = Depends(session_dep)):
    """Search across projects, tasks, goals, opportunities, contacts, memories and chats."""
    term = q.strip()
    if len(term) < 2:
        return {"query": term, "results": []}
    match = f"%{term}%"
    results = []
    for p in session.exec(select(Project).where(Project.title.ilike(match) | Project.description.ilike(match) | Project.notes.ilike(match)).limit(10)).all():
        results.append({"type": "project", "id": p.id, "title": p.title, "detail": f"{p.status} · {p.progress}%"})
    projects = {p.id: p.title for p in session.exec(select(Project)).all()}
    for t in session.exec(select(ProjectTask).where(ProjectTask.title.ilike(match) | ProjectTask.description.ilike(match)).limit(10)).all():
        results.append({"type": "task", "id": t.id, "project_id": t.project_id, "title": t.title, "detail": f"{projects.get(t.project_id, '')} · {t.status}"})
    for g in session.exec(select(Goal).where(Goal.title.ilike(match) | Goal.why.ilike(match)).limit(5)).all():
        results.append({"type": "goal", "id": g.id, "title": g.title, "detail": f"{g.area} · {g.status}"})
    for o in session.exec(select(Opportunity).where(Opportunity.title.ilike(match) | Opportunity.description.ilike(match) | Opportunity.organisation.ilike(match)).limit(10)).all():
        results.append({"type": "opportunity", "id": o.id, "title": o.title, "detail": f"{o.pipeline_stage}" + (f" · due {o.deadline}" if o.deadline else "")})
    for c in session.exec(select(Contact).where(Contact.name.ilike(match) | Contact.organisation.ilike(match) | Contact.notes.ilike(match)).limit(5)).all():
        results.append({"type": "contact", "id": c.id, "title": c.name, "detail": c.organisation or c.role})
    for m in session.exec(select(Memory).where(Memory.content.ilike(match)).limit(5)).all():
        results.append({"type": "memory", "id": m.id, "title": m.content[:120], "detail": m.category})
    for hit in chat_routes.search_chat_history(term, 10, session):
        results.append({"type": "chat", "id": hit["id"], "conversation": hit["conversation"], "title": hit["content"][:160],
                        "detail": f"{hit['conversation_title']} · {hit['speaker']} · {hit['created_at'][:10]}"})
    return {"query": term, "results": results}



@router.get("/api/approvals/pending")
def pending_approvals(session: Session = Depends(session_dep)):
    """Every crew proposal still waiting for a decision, across all chats."""
    members = {thread_id: member for thread_id, member in session.exec(
        select(ChatThread.id, CrewMember).where(ChatThread.member_id == CrewMember.id)).all()}
    rows = []
    for message in session.exec(select(ChatMessage).where(ChatMessage.approval_status == "pending").order_by(ChatMessage.id.desc())).all():
        member = members.get(message.thread_id)
        rows.append({"id": message.id, "conversation": f"member-{member.id}" if member else "main", "speaker": member.name if member else "Crew",
                     "summary": message.content, "created_at": message.created_at.isoformat()})
    for message in session.exec(select(TeamChatMessage).where(TeamChatMessage.approval_status == "pending").order_by(TeamChatMessage.id.desc())).all():
        rows.append({"id": message.id, "conversation": "main", "speaker": message.speaker, "summary": message.content, "created_at": message.created_at.isoformat()})
    return sorted(rows, key=lambda row: row["created_at"], reverse=True)
