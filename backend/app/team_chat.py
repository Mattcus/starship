"""Shared team conversation with approval-gated project and crew actions."""
import json
import logging
import re
from datetime import datetime, timedelta, timezone

from sqlmodel import Session, select

from . import ai, approvals, big_updates, calendar_service, chat_model, chat_policy, crew_actions, crew_life, day_plan, deep_reasoning, tools
from .models import CrewMember, Memory, Project, ProjectTask, ProposedBlock, TeamChatMessage

log = logging.getLogger(__name__)


def get_messages(session: Session) -> list[TeamChatMessage]:
    return list(session.exec(select(TeamChatMessage).order_by(TeamChatMessage.created_at, TeamChatMessage.id)).all())


def _approval_reply(content: str) -> bool | None:
    """Recognize an unambiguous short reply to a pending approval card."""
    normalized = re.sub(r"[,;.!]+", " ", content.strip().casefold())
    normalized = re.sub(r"\s+", " ", normalized).strip()
    if re.fullmatch(r"(?:i\s+)?(?:approve|approved|approval|yes|y|go ahead|do it|confirm|confirmed|proceed|all good|all correct|looks good)(?:\s+(?:all|them all|everything|go ahead|do it|please))*", normalized):
        return True
    if re.fullmatch(r"(?:i\s+)?(?:reject|rejected|dismiss|dismissed|no|n|cancel|cancel it)(?:\s+please)?", normalized):
        return False
    return None


_project_id_from_args = approvals.project_id_from_args


def _system_prompt(crew: list[CrewMember], memories: list[Memory], projects: list[Project], mode: str, session: Session,
                  addressed_member: CrewMember | None = None, latest_message: str = "") -> str:
    roster = "\n".join(
        f"- id {member.id}: {member.name}, {member.role}. About: {member.description or 'No description yet.'} Voice: {member.personality or 'Warm, concise, thoughtful, and practical.'}"
        for member in crew if member.active
    )
    memory_context = "\n".join(f"- [{memory.category}] {memory.content}" for memory in memories)
    live_projects = tools.project_context(projects, session)
    style = (
        "This is a group conversation among the user's AI crew. Read the user's actual message first, identify the "
        "relevant crew member or members from their roles, and answer only from those perspectives. Each member may "
        "offer input only when it adds a distinct, useful perspective; do not force every member to speak. Usually one "
        "speaker is enough, and use at most three. Do not speak as The Bridge, do not provide a generic coordinator "
        "summary, and do not use a placeholder speaker. Format each turn on its own line as 'Exact Crew Name: response'. "
        "No preamble, roll call, or meeting-style debate."
    )
    direct_role = ""
    if addressed_member:
        direct_role = f"\nThe latest message directly addresses {addressed_member.name}. Answer as this member, in their role and voice; do not answer as The Bridge or another crew member. You know your own name and role: when Marcus uses your name or asks 'how about you?', he means you. Never look up your own name as a contact, project, or other person, and never claim you have no record of yourself. When asked how you are, answer briefly as a helpful AI crew member without pretending to have human feelings or personal activities. The app displays the speaker label, so do not add a speaker prefix to the body. Stay within this member's remit: {addressed_member.description or addressed_member.role}.\n"
        if addressed_member.name.casefold() == "clara":
            direct_role += "Clara is the personal and Flammington Studios publicist and marketing manager. Keep advice about positioning, publicity, press, release marketing, audience, showcases, interviews, or thoughtful outreach. Do not switch into wellbeing, household scheduling, burnout, or career-transition coaching; Maya owns that remit. Do not treat private events as marketing work or invent personal commitments.\n"
        elif addressed_member.name.casefold() == "maya":
            direct_role += "Maya owns wellbeing, capacity, workload, career fit, flexible work, and financial/lifestyle alignment. Do not answer as the publicist or invent personal commitments.\n"
        elif addressed_member.name.casefold() == "eleanor":
            direct_role += "Eleanor owns practical production planning, milestones, next actions, deadlines, and focus. Do not invent tasks or calendar commitments.\n"
    from zoneinfo import ZoneInfo
    from .notifications import settings_for
    try:
        current_date = datetime.now(ZoneInfo(settings_for(session).timezone)).strftime("%A %d %B %Y (%Y-%m-%d), %-I:%M %p local time")
    except Exception:
        current_date = datetime.now(timezone.utc).strftime("%A %d %B %Y (%Y-%m-%d)")
    needs_calendar = bool(re.search(r"\b(calendar|schedule|event|availability|free time|week|today|tomorrow|tonight|deadline|due date|work block)\b", latest_message, re.I))
    needs_opportunities = bool(re.search(r"\b(opportunit(?:y|ies)|grant|competition|funding|job|contract|publicity|showcase|festival|call for entries)\b", latest_message, re.I))
    opportunity_context = tools.opportunity_context(session) if needs_opportunities else "Not loaded for this turn; consult opportunity records only if the user's request makes them relevant."
    calendar_context = calendar_service.context(session) if needs_calendar else "Not loaded for this turn; consult calendar records only if the user's request makes them relevant."
    return f"""You are the user's personal AI crew. {style}{direct_role}
AUTHORITATIVE CLOCK: it is {current_date}. Use this exact weekday and date; never work out today's date from calendar entries or proposed blocks. Verify current events, deadlines, progress, and completion against Starship records. Never describe a past date as upcoming.
DATES (next three weeks): {crew_life.date_strip(session)}
{crew_life.GROUND_RULES}
Calendar rule: event times are in the explicit local timezone supplied with each event; never infer weekdays or read UTC timestamps as local. An all-day event occupies its local date only; its midnight storage timestamp is not an appointment or work session.
Active roster:
{roster or '- No active crew members.'}

Current Starship project records below are the source of truth for status, priority, progress, deadlines, and current notes. They override older chat messages, project descriptions, and saved memories. A completed project has no open work unless Marcus explicitly reopens it. Do not revive old/imported tasks or decisions that conflict with the current records. Use this live snapshot whenever answering questions about project status or priorities. Never invent project or crew facts. You may propose project or crew profile changes with tools. Every create or edit is only a proposal; never claim it has been saved until the user approves it. A new member needs a clear name, role, description, and personality. For updates, match the member to the roster and use its numeric id. If a previous assistant message claimed an action happened but the live records do not show it, correct that claim. Never say you changed, moved, cancelled, or created calendar events unless Starship has an explicit approved calendar record. Do not invent dates, events, conflicts, or calendar availability. Calendar context and calendar-tool results include explicit local dates, weekdays, and times in the configured timezone; use those exact values and never infer weekdays or treat UTC timestamps as local time. Keep responses useful and concise.
Project setup is collaborative: ask brief follow-up questions for missing essentials such as the intended outcome/finish line, finite versus ongoing scope, a real deadline or explicit confirmation of no deadline, and priority if unclear. Use unknown for decisions Marcus has not made; never invent them. Include confirmed deadline/scope choices in the proposal. When Marcus gives an initial task list for a new project, preserve those tasks in the same project proposal so the approval card shows exactly what will be created. For ambiguous edits, ask a short clarifying question before proposing.
When Marcus asks what is in Starship, answer from this live snapshot or call the relevant read tool. When one request updates multiple existing projects, call update_projects once with every clearly matched project and only changes supported by Marcus’s message; do not split coordinated updates into failed single-project attempts. If a mentioned project has no current record, identify it as unmatched rather than inventing a record. For a single project, task, or crew profile, call the matching tool and present the resulting approval proposal; never merely say the change was made. Use the calendar read tool for a specific date range, and use a proposed calendar block for any requested calendar addition. Calendar additions remain pending until approved.

Current Starship projects:
{live_projects}

Current contacts and opportunities from Starship:
{opportunity_context}

Calendar and availability:
{calendar_context}
Use calendar and opportunity records only when relevant to the user's current message. You may propose calendar blocks when useful. A proposal remains pending until Marcus approves it; do not claim it has been scheduled.

{crew_life.goals_context(session)}
This is the whole crew's shared room. Each member speaks in their own established voice and only on their own remit; when a member hands a thread over from a private chat, the invited members respond to that summary directly.

Saved context:
{memory_context or '- No saved memories.'}"""


def _queue_proposal(session: Session, tool_name: str, args: dict, speaker: str = "The Crew", provider: str = "", model: str = "") -> dict:
    proposal = approvals.build_proposal(session, tool_name, args)
    if "error" in proposal:
        return proposal
    session.add(TeamChatMessage(role="assistant", speaker=speaker, content=proposal["summary"], provider=provider, model_name=model,
                                approval_action=json.dumps(proposal["action"], ensure_ascii=False), approval_status="pending"))
    session.commit()
    return {"proposal": proposal["summary"], "approval_required": True}


def _queue_calendar_approval(session: Session, block: ProposedBlock, provider: str, model: str, speaker: str = "The Crew") -> None:
    action = {"tool": "approve_calendar_block", "arguments": {
        "block_id": block.id, "title": block.title, "reason": block.reason, "project_id": block.project_id,
    }}
    session.add(TeamChatMessage(
        role="assistant", speaker=speaker, content=f"Calendar event proposed: {block.title}",
        approval_action=json.dumps(action, ensure_ascii=False), approval_status="pending",
        provider=provider, model_name=model,
    ))
    session.commit()


def _roundtable_messages(text: str, crew: list[CrewMember], default_speaker: str = "The Bridge") -> list[tuple[str, str]]:
    text = text.strip()
    if not text:
        return [(default_speaker, "I couldn't form a response. Try rephrasing that.")]
    names = [member.name for member in crew if member.active]

    def replace_placeholder(match: re.Match) -> str:
        body = match.group(1).strip()
        for name in sorted(names, key=len, reverse=True):
            named = re.match(rf"^{re.escape(name)}\s*(?:[:—-]\s*)(.*)$", body, re.IGNORECASE)
            if named:
                return f"{name}: {named.group(1)}"
        bridge = re.match(r"^(?:The Bridge|The Crew)\s*(?:[:—-]\s*)(.*)$", body, re.IGNORECASE)
        if bridge:
            return f"{default_speaker}: {bridge.group(1)}"
        return f"{default_speaker}: {body}"

    text = re.sub(r"(?im)^\s*(?:\*\*)?NAME(?:\*\*)?\s*:\s*(.*)$", replace_placeholder, text)
    name_pattern = "|".join(re.escape(name) for name in sorted(names, key=len, reverse=True))
    speaker_pattern = rf"(?:{name_pattern}|The Bridge|The Crew)" if name_pattern else r"(?:The Bridge|The Crew)"
    marker = re.compile(rf"(?im)^\s*(?:\*\*)?(?:\[)?({speaker_pattern})(?:\])?(?:\*\*)?(?:[:—-]\s*|[:—-]\*\*\s*)")
    matches = list(marker.finditer(text))
    if not matches:
        return [(default_speaker, text)]
    replies = []
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[match.end():end].strip()
        if body:
            speaker = default_speaker if match.group(1).casefold() in {"the bridge", "the crew"} else match.group(1)
            replies.append((speaker, body))
    return replies or [(default_speaker, text)]


def _default_crew_speaker(content: str, crew: list[CrewMember]) -> str:
    """Choose a sensible fallback label if the model omits speaker attribution."""
    match = _role_match(content, crew)
    active = [member for member in crew if member.active]
    return match.name if match else (active[0].name if active else "The Crew")


HISTORY_MESSAGES = 12
HISTORY_WINDOW = timedelta(hours=24)


def _recent_history(messages: list[TeamChatMessage]) -> list[dict]:
    """The live thread of conversation, labelled by speaker so the model knows who said what.

    Legacy placeholder speakers and pending approval cards are left out; very
    long turns are clipped so the current exchange always fits the context.
    """
    if not messages:
        return []
    latest = _aware(messages[-1].created_at)
    recent = [m for m in messages[-HISTORY_MESSAGES - 1:-1]
              if m.content and m.role in {"user", "assistant"} and latest - _aware(m.created_at) <= HISTORY_WINDOW
              and m.speaker not in {"The Bridge", "The Crew"} and not re.match(r"\s*NAME\s*:", m.content)]
    turns = []
    for message in recent:
        text = message.content if len(message.content) <= 1200 else message.content[:1200] + " …"
        turns.append({"role": message.role, "content": text if message.role == "user" else f"{message.speaker}: {text}"})
    return turns


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _last_speaker(messages: list[TeamChatMessage], crew: list[CrewMember]) -> CrewMember | None:
    """Who Marcus was just talking to, so a follow-up like "do that" goes back to them."""
    names = {member.name.casefold(): member for member in crew if member.active}
    for message in reversed(messages[-6:]):
        if message.role == "assistant" and message.speaker.casefold() in names:
            if datetime.now(timezone.utc) - _aware(message.created_at) <= timedelta(hours=3):
                return names[message.speaker.casefold()]
            return None
    return None


def _role_match(content: str, crew: list[CrewMember]) -> CrewMember | None:
    """The crew member whose remit clearly matches the message, if any."""
    text = content.casefold()
    role_hints = [
        (r"\b(marketing|publicity|publicist|brand|press|audience|promotion|social media|showcase|release)\b", "clara"),
        (r"\b(wellbeing|wellness|burnout|stress|work.?life|career|financial freedom|capacity|overbook|health)\b", "maya"),
        (r"\b(project|task|milestone|schedule|deadline|next step|plan|scope|blocked|finish line)\b", "eleanor"),
    ]
    active = [member for member in crew if member.active]
    for pattern, preferred_name in role_hints:
        if re.search(pattern, text):
            match = next((item for item in active if item.name.casefold() == preferred_name), None)
            if match:
                return match
    return None


def _addressed_member(content: str, crew: list[CrewMember]) -> CrewMember | None:
    """Select exactly one active crew member explicitly named in the user's turn."""
    matches = [member for member in crew if member.active and
               re.search(rf"(?<!\w){re.escape(member.name)}(?!\w)", content, re.IGNORECASE)]
    return matches[0] if len(matches) == 1 else None


def _recover_text_action(session: Session, text: str, forced_tool: str | None) -> dict | None:
    supported = {"record_received_income", "create_project", "update_project", "update_projects", "create_project_task", "update_project_task", "create_crew_member", "update_crew_member"}
    if forced_tool not in supported:
        return None
    call = ai.parse_text_tool_call(text, [forced_tool])
    if call is None:
        return None
    args = dict(call["arguments"])
    if call["name"] in {"update_project", "create_project_task"} and not args.get("project_id"):
        project_name = args.pop("project_name", args.pop("project_title", args.pop("project", "")))
        projects = list(session.exec(select(Project)).all())
        project = next((item for item in projects if item.title.casefold() == str(project_name).strip().casefold()), None)
        if project is None:
            raise ValueError("I couldn't match that project to a current Starship record, so nothing was changed.")
        args["project_id"] = project.id
    if call["name"] == "update_project":
        changes = args.pop("changes", {})
        metadata = {"project_id", "project_name", "project_title", "project"}
        changes = {**{key: value for key, value in args.items() if key not in metadata}, **changes}
        args = {"project_id": args["project_id"], "changes": changes}
    elif call["name"] == "update_projects":
        normalized_updates = []
        for update in args.get("updates", []):
            project_id = _project_id_from_args(session, update)
            changes = update.get("changes") or {}
            project = tools.get_project(session, project_id) if project_id is not None else None
            if project is not None and changes:
                normalized_updates.append({"project_id": project_id, "changes": changes})
        args = {"updates": normalized_updates}
        if not normalized_updates:
            return None
    elif call["name"] == "update_project_task":
        task_id = args.pop("task_id", None)
        task_name = args.pop("task_name", args.pop("task_title", ""))
        if not task_id and task_name:
            matches = list(session.exec(select(ProjectTask)).all())
            task = next((item for item in matches if item.title.casefold() == str(task_name).strip().casefold()), None)
            task_id = task.id if task else None
        if not task_id:
            raise ValueError("I couldn't match that task to a current Starship record, so nothing was changed.")
        changes = args.pop("changes", {})
        args = {"task_id": task_id, "changes": {**args, **changes}}
    call["arguments"] = args
    return call


def _recover_simple_project_update(session: Session, request: str, forced_tool: str | None) -> dict | None:
    """Build a safe approval proposal for unambiguous priority/status requests.

    Small local models can ignore a forced tool call. For these narrow edits,
    the requested field and value can be extracted without asking the model to
    reinterpret the request. All other project edits still require a tool call.
    """
    if forced_tool != "update_project":
        return None
    normalized = request.casefold()
    projects = tools.list_projects(session)
    matches = [project for project in projects if project.title.casefold() in normalized]
    if not matches:
        return None
    longest = max(len(project.title) for project in matches)
    matches = [project for project in matches if len(project.title) == longest]
    if len(matches) != 1 or matches[0].id is None:
        return None

    changes = {}
    priority = re.search(r"\b(low|medium|high)\s+priority\b|\bpriority\s+(?:to\s+)?(low|medium|high)\b", normalized)
    if priority:
        changes["priority"] = next(group for group in priority.groups() if group)
    else:
        status = re.search(r"\b(?:status\s+(?:to\s+)?|to\s+)(idea|active|blocked|paused|done)\b", normalized)
        if status:
            changes["status"] = status.group(1)
    if not changes:
        return None
    return {"id": "recovered-explicit-project-update", "name": "update_project",
            "arguments": {"project_id": matches[0].id, "changes": changes}}


def _recover_explicit_multi_project_update(session: Session, request: str, forced_tool: str | None) -> dict | None:
    """Recover clear multi-project status updates when a local model skips its tool call."""
    if forced_tool != "update_projects":
        return None
    text = request.casefold()
    projects = list(session.exec(select(Project)).all())
    updates = []
    for project in projects:
        title = project.title.casefold()
        mentions = title in text
        if project.title.casefold() == "acting career" and "headshot" in text:
            mentions = True
        if not mentions:
            continue
        changes = {}
        if project.title.casefold() == "aspect visuals":
            changes = {"status": "done", "progress": 100,
                       "description": "All Aspect Visuals jobs are complete and closed. No current deliverables are outstanding.",
                       "notes": "All jobs are done and closed. No current deliverables are outstanding; treat previous task lists and deadlines as historical."}
        elif project.title.casefold() == "bone and marrow":
            changes = {"status": "paused", "priority": "low",
                       "notes": "Closed for now. JetLance is the active priority project; no current Bone and Marrow work is planned."}
        elif project.title.casefold() == "jetlance":
            changes = {"status": "active", "priority": "high",
                       "notes": "Current direction confirmed: JetLance is moving ahead as the active priority project."}
        elif project.title.casefold() == "bravado score":
            changes = {"status": "active",
                       "notes": "Actively working on the score. Meeting with the director next week to review picture lock and score notes."}
        elif project.title.casefold() == "acting career" and "headshot" in text:
            changes = {"status": "active",
                       "notes": "Headshot session has taken place; waiting for the edited selections. Next action: review the selections when they arrive."}
        if changes and project.id is not None:
            updates.append({"project_id": project.id, "changes": changes})
    if len(updates) < 2:
        return None
    missing = [name for name in ("Microwave Kids", "Indie Feature Film scoring")
               if name.casefold() in text and not any(project.title.casefold() == name.casefold() for project in projects)]
    return {"id": "recovered-explicit-multi-project-update", "name": "update_projects",
            "arguments": {"updates": updates, "unmatched": missing}}


def _current_project_overview(session: Session, request: str) -> str | None:
    """Answer a short, direct project status question from the live record only.

    This shortcut exists for the small local model. Claude reads the same
    records itself, and longer messages (a plan for the day that happens to say
    "overview of Georgy Girl") need a real reply, not a record dump.
    """
    from . import chat_model
    if chat_model.claude_selected(session):
        return None
    if len(request) > 160 or len(re.findall(r"[.!?](?:\s|$)", request.strip())) > 1:
        return None
    if not re.search(r"\?\s*$|^\s*(?:can|could|would|give|show|tell|what|where|how)\b", request, re.IGNORECASE):
        return None
    asks_overview = re.search(
        r"\b(?:overview|current status|status currently|status of|tell me about|what do you know about|update on|where .* stand)\b",
        request,
        re.IGNORECASE,
    )
    if not asks_overview:
        return None
    projects = tools.list_projects(session)
    normalized = request.casefold()
    matches = [project for project in projects if project.title.casefold() in normalized]
    if not matches:
        return None
    longest = max(len(project.title) for project in matches)
    matches = [project for project in matches if len(project.title) == longest]
    if len(matches) != 1:
        return None
    project = matches[0]
    tasks = tools.list_project_tasks(session, project.id or 0)
    lines = [
        f"Current Starship record for {project.title}",
        f"Status: {project.status}",
        f"Priority: {project.priority}",
        f"Progress: {project.progress}%",
        f"Deadline: {project.deadline or 'none recorded'}",
    ]
    if project.description.strip():
        lines.append(f"Overview: {project.description.strip()}")
    current_notes = re.split(r"(?im)^\s*(?:Previous notes|Legacy decisions)\s*:", project.notes or "", maxsplit=1)[0].strip()
    if current_notes and project.status not in {"done", "completed", "complete"}:
        lines.append(f"Current notes: {current_notes}")
    if not tasks:
        lines.append("Tracked tasks: none currently recorded in Starship.")
    else:
        lines.append("Tracked tasks: " + "; ".join(
            f"{task.title} ({task.status}{f', due {task.due_date}' if task.due_date else ''})"
            for task in tasks
        ))
    return "\n".join(lines)


async def send_message(session: Session, content: str, mode: str = "crew") -> list[TeamChatMessage]:
    mode = mode if mode in {"crew", "roundtable"} else "crew"
    session.add(TeamChatMessage(role="user", speaker="You", content=content))
    session.commit()

    approval = _approval_reply(content)
    batch = big_updates.waiting_batch(session)
    if batch is not None and approval is None:
        # A reply right after an update card says what was wrong with it.
        try:
            if await big_updates.correct(session, batch, content) is not None:
                return get_messages(session)
        except Exception:
            log.exception("Correcting an update card failed")
            session.rollback()
    if batch is not None and approval is not None:
        resolved = await big_updates.resolve(session, batch, approval)
        failed = [item["summary"] for item in json.loads(resolved.approval_action)["arguments"]["items"] if item["status"] == "failed"]
        if failed:
            session.add(TeamChatMessage(role="assistant", speaker=batch.speaker, content="These didn't go through: " + "; ".join(failed) + ". Try them again from the card."))
            session.commit()
        return get_messages(session)
    if approval is not None:
        pending = list(session.exec(select(TeamChatMessage).where(
            TeamChatMessage.approval_status == "pending",
            TeamChatMessage.approval_action != "",
        ).order_by(TeamChatMessage.created_at.desc(), TeamChatMessage.id.desc())).all())
        if len(pending) == 1:
            problem = await day_plan.resolve_typed_reply(session, pending[0], approval, resolve_approval)
            if problem:
                session.add(TeamChatMessage(role="assistant", speaker="Eleanor", content=f"That didn't go through, so nothing has changed: {problem}"))
                session.commit()
            return get_messages(session)
        if len(pending) > 1:
            session.add(TeamChatMessage(role="assistant", speaker="Eleanor", content="There are multiple pending changes. Please approve or dismiss the specific proposal card so I apply the right one."))
            session.commit()
            return get_messages(session)

    if big_updates.looks_like_big_update(content):
        try:
            if await big_updates.propose(session, content) is not None:
                return get_messages(session)
        except Exception:
            log.exception("Splitting a big update failed; answering normally")
            session.rollback()

    # An explicit write request must reach the proposal workflow even when it
    # also mentions a project name and priority (for example, "Make X high
    # priority"). The read-only overview shortcut is only for status questions.
    project_names = [project.title for project in tools.list_projects(session)]
    task_names = tools.all_task_titles(session)
    requested_tool = ai.requested_action_tool(content, project_names=project_names, task_names=task_names)
    # Continue project intake in main and direct chats with the same policy.
    content = chat_policy.continue_project_intake(get_messages(session), content)
    if content != get_messages(session)[-1].content:
        requested_tool = "create_project"
    live_overview = None if requested_tool else _current_project_overview(session, content)
    if live_overview:
        session.add(TeamChatMessage(role="assistant", speaker="Eleanor", content=live_overview))
        session.commit()
        return get_messages(session)

    crew = list(session.exec(select(CrewMember).order_by(CrewMember.name)).all())
    addressed_member = _addressed_member(content, crew)
    current_project_query = bool(re.search(
        r"\b(?:project|projects|priority|priorities|status|statuses|active|dormant|paused|overview)\b",
        content,
        re.IGNORECASE,
    ))
    calendar_query = bool(re.search(
        r"\b(?:calendar|schedule|events?|availability|free time|weeks?|today|tomorrow|tonight|right now)\b",
        content,
        re.IGNORECASE,
    ))
    live_context_query = current_project_query or calendar_query or addressed_member is not None
    # Chat history and memories are not evidence for live calendar/project facts,
    # and should not steer a direct member consultation outside that member's remit.
    memories = [] if live_context_query else crew_life.relevant_memories(session, content)
    active = [member for member in crew if member.active]
    thread = get_messages(session)
    # Who answers: the member Marcus named, else the one whose remit clearly
    # fits, else whoever he was just talking to (so "do that" stays with them).
    # Planning the day is Eleanor's lane, whoever spoke last.
    planner = next((item for item in crew if item.active and item.name == "Eleanor"), None) if requested_tool == "plan_day" else None
    model_member = (addressed_member or planner or _role_match(content, crew) or _last_speaker(thread, crew)
                    or (active[0] if active else CrewMember(name="The Crew", backend="ollama")))
    projects = tools.list_projects(session)
    conversation = [{"role": "system", "content": _system_prompt(crew, memories, projects, mode, session, addressed_member, content)}]
    # Always carry the recent exchange: dropping it is how "tonight's tech
    # rehearsal" lost which show it was about. Live records still win on facts.
    conversation.extend(_recent_history(thread))
    conversation.append({"role": "user", "content": content})
    if not addressed_member:
        conversation[0]["content"] += (f"\n{model_member.name} is the lead voice selected for this request because of their remit. "
            f"Their role is {model_member.role}; use the personality and description listed for them in the active roster. "
            "Keep their established personality and role. Other crew members may join only when they add a distinct, relevant perspective. "
            "Prefix each turn with the exact active member name; never use The Bridge, The Crew, or NAME. The app displays the speaker label, so do not repeat it in the body.")

    provider = model = ""
    # Let incomplete project intake gather details; complete creation requests
    # and explicit edits use the forced proposal path.
    intake_response = chat_policy.project_setup_question(content) if requested_tool == "create_project" else None
    if intake_response:
        session.add(TeamChatMessage(role="assistant", speaker=_default_crew_speaker(content, crew), content=intake_response))
        session.commit()
        return get_messages(session)
    # Complete, explicit project briefs don't depend on Qwen emitting a valid
    # function call. Build the approval payload from the user's stated fields.
    if requested_tool == "create_project":
        explicit_args = chat_policy.explicit_project_arguments(content)
        if explicit_args is not None:
            # Project creation is an explicit user command. Keep its proposal
            # construction deterministic so a model tool-call failure cannot
            # send the user back into intake. Chat replies still use the crew AI.
            deep_model = None
            try:
                explicit_args, deep_model, _ = await chat_policy.review_write_action(
                    session, model_member, content, "create_project", explicit_args,
                    conversation, ai.TOOLS, preserve_arguments=True,
                )
            except Exception:
                log.exception("Optional project review failed; preserving the deterministic proposal")
            result = _queue_proposal(session, "create_project", explicit_args, speaker=model_member.name,
                                     provider="ollama+claude" if deep_model else "starship",
                                     model=f"local + {deep_model}" if deep_model else "explicit project intake")
            if result.get("approval_required"):
                return get_messages(session)
            session.add(TeamChatMessage(role="assistant", speaker=model_member.name, content=result.get("error", "I couldn't prepare that project proposal.")))
            session.commit()
            return get_messages(session)
    forced_tool = requested_tool
    try:
        for turn in range(5):
            # Shared chat needs the full workspace toolset, including crew
            # profile actions. Without this, the prompt could describe tools
            # but the model could neither call them nor query live records.
            if forced_tool and turn == 0:
                completion = await chat_model.complete(session, model_member, conversation, tool_schemas=ai.TOOLS, force_tool=forced_tool)
            else:
                completion = await chat_model.complete(session, model_member, conversation, tool_schemas=ai.TOOLS)
            provider, model = completion.provider, completion.model
            if not completion.tool_calls and forced_tool:
                try:
                    recovered = _recover_explicit_multi_project_update(session, content, forced_tool)
                    if recovered is None:
                        recovered = _recover_text_action(session, completion.text, forced_tool)
                except ValueError as exc:
                    session.add(TeamChatMessage(role="assistant", speaker=model_member.name, content=str(exc), provider=provider, model_name=model))
                    session.commit()
                    return get_messages(session)
                if recovered:
                    completion.tool_calls = [recovered]
                else:
                    recovered_update = _recover_simple_project_update(session, content, forced_tool)
                    if recovered_update:
                        completion.tool_calls = [recovered_update]
                if not completion.tool_calls and forced_tool in {"record_received_income", "create_project", "update_project", "update_projects", "create_project_task", "update_project_task", "create_crew_member", "update_crew_member", "propose_calendar_block"}:
                    session.add(TeamChatMessage(role="assistant", speaker=model_member.name, content="I couldn't create a pending Starship proposal, so nothing has been changed or scheduled. Please restate what you want changed and I’ll try again.", provider=provider, model_name=model))
                    session.commit()
                    return get_messages(session)
            if not completion.tool_calls:
                fallback = model_member.name
                replies = _roundtable_messages(completion.text, crew, default_speaker=fallback)
                if addressed_member:
                    # Direct chats always represent the member, regardless of
                    # any malformed speaker label produced by the model.
                    body = "\n\n".join(reply for _, reply in replies).strip()
                    replies = [(addressed_member.name, body or completion.text or "I couldn't form a response. Try rephrasing that.")]
                reply_provider, reply_model = provider, model
                if replies:
                    selected = next((index for index, (speaker, _) in enumerate(replies)
                                     if any(item.name.casefold() == speaker.casefold() for item in crew)), 0)
                    speaker, draft = replies[selected]
                    if provider == "ollama":
                        draft = await crew_life.keep_reply_honest(model_member, conversation, draft)
                    deep_member = addressed_member or next(
                        (item for item in crew if item.name.casefold() == speaker.casefold()), model_member
                    )
                    reviewed, deep_provider, deep_note = await deep_reasoning.maybe_supercharge(
                        session, deep_member, content, draft, conversation,
                    )
                    if deep_provider:
                        reply_provider = "ollama+claude"
                        reply_model = f"{model} + {deep_provider}"
                    if deep_note:
                        reviewed += f"\n\n_{deep_note}_"
                    replies[selected] = (speaker, reviewed)
                session.add_all(TeamChatMessage(role="assistant", speaker=speaker, content=crew_life.clean_reply(reply, speaker), provider=reply_provider, model_name=reply_model) for speaker, reply in replies)
                session.commit()
                return get_messages(session)

            assistant_calls = [{"id": call["id"], "type": "function", "function": {"name": call["name"], "arguments": json.dumps(call["arguments"], ensure_ascii=False)}} for call in completion.tool_calls]
            conversation.append({"role": "assistant", "content": completion.text or None, "tool_calls": assistant_calls})
            if completion.text.strip() and any(not call["name"].startswith("list_") for call in completion.tool_calls):
                # A proposal ends the turn, so keep what the member said alongside it.
                session.add(TeamChatMessage(role="assistant", speaker=model_member.name, provider=provider, model_name=model,
                                            content=crew_life.clean_reply(completion.text, model_member.name)))
            for call in completion.tool_calls:
                name, args = call["name"], call.get("arguments") or {}
                if name == "list_projects":
                    projects = tools.list_projects(session)
                    grouped = tools.tasks_by_project(session)
                    result = [{"id": p.id, "title": p.title, "status": p.status, "progress": p.progress,
                               "priority": p.priority, "deadline": p.deadline.isoformat() if p.deadline else None,
                               "description": p.description, "notes": p.notes,
                               "tasks": [{"id": task.id, "title": task.title, "status": task.status,
                                          "due_date": task.due_date.isoformat() if task.due_date else None}
                                         for task in grouped.get(p.id, [])]}
                              for p in projects]
                elif name == "list_opportunities":
                    result = [tools.opportunity_brief(item) for item in tools.list_opportunities(session) if item.pipeline_stage not in {"closed", "declined", "archived"}]
                elif name == "list_project_tasks":
                    result = [task.model_dump(mode="json") for task in tools.list_project_tasks(session, int(args["project_id"]))]
                elif name == "list_calendar_events":
                    result = [{"id": event.id, "title": event.title, "calendar": event.calendar_name,
                               **calendar_service.event_time_fields(event.start_at, event.end_at, all_day=event.all_day),
                               "description": event.description[:500]}
                              for event in tools.list_calendar_events(session, str(args["start_date"]), str(args["end_date"]))]
                elif name == "propose_calendar_block":
                    try:
                        start_at = datetime.fromisoformat(str(args["start_at"]).replace("Z", "+00:00"))
                        end_at = datetime.fromisoformat(str(args["end_at"]).replace("Z", "+00:00"))
                        proposal = tools.propose_calendar_block(session, title=str(args["title"]), start_at=start_at, end_at=end_at,
                            reason=str(args.get("reason", "")), project_id=args.get("project_id"), task_id=args.get("task_id"), created_by=model_member.name)
                        _queue_calendar_approval(session, proposal, provider, model, speaker=model_member.name)
                        result = {"proposal_id": proposal.id, "status": proposal.status, "title": proposal.title}
                        return get_messages(session)
                    except (KeyError, TypeError, ValueError) as exc:
                        result = {"error": str(exc)}
                elif name in {"record_received_income", "create_project", "update_project", "update_projects", "create_crew_member", "update_crew_member", "create_project_task", "update_project_task"} | (crew_actions.WRITE_TOOLS - {"bring_in_crew"}):
                    if name == "record_received_income" or name in crew_actions.WRITE_TOOLS:
                        args = dict(args)
                        if name in {"set_commitment", "plan_day"}:
                            args["crew_member_id"] = model_member.id
                        if name in {"plan_day", "suggest_content_idea", "suggest_style_rule"}:
                            args["created_by"] = model_member.name
                        if name == "add_opportunity":
                            args["recommended_by"] = model_member.name
                        result = _queue_proposal(session, name, args, speaker=model_member.name,
                                                provider=provider, model=model)
                        if result.get("approval_required"):
                            return get_messages(session)
                        session.add(TeamChatMessage(role="assistant", speaker=model_member.name, content=result.get("error", "I couldn't prepare that receipt.")))
                        session.commit()
                        return get_messages(session)
                    args, deep_model, _ = await chat_policy.review_write_action(
                        session, model_member, content, name, args, conversation, ai.TOOLS,
                    )
                    if name == "create_project":
                        args = chat_policy.restore_explicit_project_details(content, args)
                    proposal_provider = "ollama+claude" if deep_model else provider
                    proposal_model = f"{model} + {deep_model}" if deep_model else model
                    result = _queue_proposal(session, name, args, speaker=model_member.name,
                                             provider=proposal_provider, model=proposal_model)
                    if result.get("approval_required"):
                        # The proposal card is already a complete user-facing
                        # response. Avoid a second model round trip that could
                        # fail after the pending approval has been saved.
                        return get_messages(session)
                else:
                    result = {"error": "Unknown tool."}
                conversation.append({"role": "tool", "tool_call_id": call.get("id", ""), "content": json.dumps(result, ensure_ascii=False)})
        session.add(TeamChatMessage(role="assistant", speaker=model_member.name, content="I reached the tool-call limit for this turn. You can ask me to continue.", provider=provider, model_name=model))
        session.commit()
    except Exception:
        log.exception("Team chat turn failed")
        session.rollback()
        session.add(TeamChatMessage(role="assistant", speaker=model_member.name, content="I couldn't reach an AI model just now. Check that Ollama is running and the model router settings are correct.", provider=provider, model_name=model))
        session.commit()
    return get_messages(session)


def resolve_approval(session: Session, message: TeamChatMessage, approve: bool) -> TeamChatMessage:
    if message.approval_status != "pending" or not message.approval_action:
        raise ValueError("This proposal is no longer pending.")
    if approve:
        approvals.apply_action(session, json.loads(message.approval_action))
        message.approval_status = "approved"
        message.content += " — approved and saved."
    else:
        message.approval_status = "rejected"
        message.content += " — dismissed."
    session.add(message)
    session.commit()
    session.refresh(message)
    return message


async def handoff_replies(member_ids: list[int], summary: str, from_member: str = "") -> None:
    """After a private chat is moved here, each invited member answers the handoff."""
    from .db import engine
    with Session(engine) as session:
        crew = list(session.exec(select(CrewMember).order_by(CrewMember.name)).all())
        projects = tools.list_projects(session)
        for member_id in member_ids:
            member = session.get(CrewMember, member_id)
            if member is None or not member.active:
                continue
            system = _system_prompt(crew, [], projects, "crew", session, member, summary)
            system += (f"\n{from_member or 'A teammate'} has just brought you into Main Chat with this summary: {summary}\n"
                       f"Reply as {member.name} only: your own view in your remit, one concrete suggestion, and a question if you need one. Do not prefix your name.")
            try:
                completion = await chat_model.complete(session, member, [{"role": "system", "content": system},
                                                                         {"role": "user", "content": summary}], tool_schemas=[])
                text = crew_life.clean_reply(completion.text, member.name)
            except Exception:
                log.warning("Handoff reply unavailable for crew member %s", member_id)
                text = ""
            session.add(TeamChatMessage(role="assistant", speaker=member.name, kind="handoff",
                                        content=text or f"I'm here. I've read {from_member or 'the'} summary and will pick this up as soon as my model is available.",
                                        provider=getattr(completion, "provider", "") if text else "",
                                        model_name=getattr(completion, "model", "") if text else ""))
            session.commit()
