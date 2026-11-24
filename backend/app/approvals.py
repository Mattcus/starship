"""Approval-gated crew actions shared by private chats and Main Chat.

A crew member's write request becomes a proposal (summary + JSON action) that
is stored on the chat message. Nothing changes until Marcus approves it, at
which point apply_action() performs the write.
"""
from datetime import date

from sqlmodel import Session, select

from . import tools
from .models import CrewMember, Project, ProjectTask, ReceivedIncome

EXTRA_BUILDERS: dict = {}
EXTRA_APPLIERS: dict = {}


def project_id_from_args(session: Session, args: dict) -> int | None:
    """Resolve the model's project reference to a real Starship project ID.

    Models sometimes return the project title even though the tool schema asks
    for an integer ID. Resolve exact titles at the database boundary so that
    this becomes a useful proposal instead of an unhandled ValueError.
    """
    value = args.get("project_id")
    if value is None:
        value = args.get("project_name", args.get("project_title", args.get("project")))
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        title = str(value).strip()
        matches = list(session.exec(select(Project).where(Project.title.ilike(title))).all())
        if len(matches) == 1:
            return int(matches[0].id)
        return None



def build_proposal(session: Session, tool_name: str, args: dict) -> dict:
    """Validate a crew write request; return {summary, action} or {error}."""
    if tool_name in EXTRA_BUILDERS:
        return EXTRA_BUILDERS[tool_name](session, args)
    if tool_name == "record_received_income":
        project_id = int(args.get("project_id", 0))
        project = tools.get_project(session, project_id)
        if project is None:
            return {"error": "I couldn't match that receipt to an existing project. Please name the project."}
        try:
            amount = float(args.get("amount", 0))
            received_on = date.fromisoformat(str(args.get("received_on", "")))
        except (TypeError, ValueError):
            return {"error": "I need a valid amount and the date the money arrived before preparing the receipt."}
        if amount <= 0:
            return {"error": "The received amount must be greater than zero."}
        receipt_type = str(args.get("receipt_type", "payment"))
        if receipt_type not in {"payment", "deposit", "milestone", "royalty", "product_sale", "other"}:
            receipt_type = "payment"
        payload = {"project_id": project_id, "amount": round(amount, 2), "received_on": received_on.isoformat(),
                   "receipt_type": receipt_type, "note": str(args.get("note", ""))[:500]}
        summary = f"Record ${amount:,.2f} received for {project.title} on {received_on.isoformat()}"
    elif tool_name == "create_project":
        project_args = {key: value for key, value in args.items() if key != "initial_tasks"}
        project = Project(**project_args)
        duplicate = session.exec(select(Project).where(Project.title.ilike(project.title.strip()))).first()
        if duplicate:
            return {"error": f"A project named {duplicate.title} already exists in Starship. I haven't created a duplicate; use that existing record for the requested changes or tasks."}
        payload = project.model_dump(mode="json", exclude={"id", "created_at", "updated_at"})
        payload["initial_tasks"] = [item for item in args.get("initial_tasks", []) if str(item.get("title", "")).strip()]
        summary = f"Create project: {project.title}"
    elif tool_name == "update_project":
        project_id = project_id_from_args(session, args)
        if project_id is None:
            return {"error": f"I couldn't match '{args.get('project_id', args.get('project_name', ''))}' to one current Starship project."}
        existing = tools.get_project(session, project_id)
        if existing is None:
            return {"error": f"Project {project_id} was not found."}
        changes = {k: v for k, v in (args.get("changes") or {}).items() if k in set(Project.model_fields) - {"id", "created_at", "updated_at"}}
        if not changes:
            return {"error": "No editable project fields were provided."}
        payload, summary = {"project_id": project_id, "changes": changes}, f"Update project: {existing.title}"
    elif tool_name == "update_projects":
        updates = []
        labels = []
        editable = set(Project.model_fields) - {"id", "created_at", "updated_at"}
        for update in args.get("updates") or []:
            project_id = project_id_from_args(session, update)
            project = tools.get_project(session, project_id) if project_id is not None else None
            changes = {key: value for key, value in (update.get("changes") or {}).items() if key in editable}
            if project is None or not changes:
                continue
            updates.append({"project_id": project_id, "changes": changes})
            labels.append(project.title)
        if not updates:
            return {"error": "No valid existing project updates were provided."}
        payload = {"updates": updates}
        if args.get("unmatched"):
            payload["unmatched"] = [str(name) for name in args["unmatched"]]
        summary = "Update Starship projects: " + ", ".join(labels)
        if args.get("unmatched"):
            summary += ". No current project record found for: " + ", ".join(str(name) for name in args["unmatched"])
    elif tool_name == "create_project_task":
        project_id = project_id_from_args(session, args)
        if project_id is None:
            return {"error": f"I couldn't match '{args.get('project_id', args.get('project_name', ''))}' to one current Starship project."}
        project = tools.get_project(session, project_id)
        if project is None:
            return {"error": f"Project {project_id} was not found."}
        task_data = {key: args[key] for key in ("title", "section", "description", "estimate_minutes", "due_date") if key in args}
        payload, summary = {"project_id": project_id, **task_data}, f"Add task to {project.title}: {task_data['title']}"
    elif tool_name == "update_project_task":
        task_id = int(args["task_id"])
        task = session.get(ProjectTask, task_id)
        if task is None:
            return {"error": f"Task {task_id} was not found."}
        changes = {key: value for key, value in (args.get("changes") or {}).items() if key in {"title", "section", "description", "status", "estimate_minutes", "due_date"}}
        if not changes:
            return {"error": "No editable task fields were provided."}
        payload, summary = {"task_id": task_id, "changes": changes}, f"Update task: {task.title}"
    elif tool_name == "create_crew_member":
        name = str(args.get("name", "")).strip()
        if not name:
            return {"error": "A crew member name is required."}
        duplicate = session.exec(select(CrewMember).where(CrewMember.name.ilike(name))).first()
        if duplicate:
            return {"error": f"A crew member named {duplicate.name} already exists. Propose an update instead."}
        member = CrewMember(**{**args, "name": name})
        payload = member.model_dump(mode="json", exclude={"id", "created_at", "updated_at"})
        summary = f"Add crew member: {member.name} — {member.role}"
    elif tool_name == "update_crew_member":
        member_id = int(args["member_id"])
        existing = tools.get_crew_member(session, member_id)
        if existing is None:
            return {"error": f"Crew member {member_id} was not found."}
        allowed = {"name", "role", "description", "personality", "avatar", "active", "check_in_style", "check_in_frequency", "quiet_hours"}
        changes = {k: v for k, v in (args.get("changes") or {}).items() if k in allowed}
        if not changes:
            return {"error": "No editable crew profile fields were provided."}
        if changes.get("name") and changes["name"].casefold() != existing.name.casefold():
            duplicate = session.exec(select(CrewMember).where(CrewMember.name.ilike(str(changes["name"]).strip()))).first()
            if duplicate and duplicate.id != existing.id:
                return {"error": f"A crew member named {duplicate.name} already exists."}
        summary = f"Update crew profile: {existing.name}"
        payload = {"member_id": member_id, "changes": changes}
    else:
        return {"error": "Unknown action."}

    return {"summary": summary, "action": {"tool": tool_name, "arguments": payload}}


def apply_action(session: Session, action: dict) -> None:
    """Perform an approved action. Raises ValueError when it can no longer apply."""
    args = action["arguments"]
    if action["tool"] in EXTRA_APPLIERS:
        EXTRA_APPLIERS[action["tool"]](session, args)
        return
    args = action["arguments"]
    if action["tool"] == "record_received_income":
        project_id = int(args["project_id"])
        if session.get(Project, project_id) is None:
            raise ValueError("The linked project no longer exists.")
        amount = float(args["amount"])
        received_on = date.fromisoformat(str(args["received_on"]))
        if amount <= 0:
            raise ValueError("The received amount must be greater than zero.")
        session.add(ReceivedIncome(project_id=project_id, amount_cents=round(amount * 100), received_on=received_on,
            receipt_type=str(args.get("receipt_type", "payment")), note=str(args.get("note", "")).strip()[:500]))
    elif action["tool"] == "create_project":
        initial_tasks = args.pop("initial_tasks", [])
        tools.create_project_with_tasks(session, Project(**args), initial_tasks)
    elif action["tool"] == "update_project":
        if tools.update_project(session, int(args["project_id"]), args["changes"]) is None:
            raise ValueError("The project no longer exists.")
    elif action["tool"] == "update_projects":
        updates = args.get("updates") or []
        # Validate the complete batch before applying any changes so an
        # incomplete or stale proposal cannot be partially saved.
        for update in updates:
            project_id = int(update["project_id"])
            if tools.get_project(session, project_id) is None:
                raise ValueError("A project in this proposal no longer exists. Nothing was saved.")
            deadline = update.get("changes", {}).get("deadline")
            if isinstance(deadline, str) and deadline:
                date.fromisoformat(deadline)
        for update in updates:
            if tools.update_project(session, int(update["project_id"]), update["changes"]) is None:
                raise ValueError("A project in this proposal no longer exists. Nothing was saved.")
    elif action["tool"] == "create_crew_member":
        args["id"] = None
        tools.create_crew_member(session, CrewMember(**args))
    elif action["tool"] == "update_crew_member":
        if tools.update_crew_member(session, int(args["member_id"]), args["changes"]) is None:
            raise ValueError("The crew member no longer exists.")
    elif action["tool"] == "create_project_task":
        data = dict(args)
        data.pop("suggested", None)
        project_id = int(data.pop("project_id"))
        if isinstance(data.get("due_date"), str):
            data["due_date"] = date.fromisoformat(data["due_date"]) if data["due_date"] else None
        tools.create_project_task(session, project_id, ProjectTask(**data), source="crew")
    elif action["tool"] == "update_project_task":
        if tools.update_project_task(session, int(args["task_id"]), args["changes"]) is None:
            raise ValueError("The task no longer exists.")
    elif action["tool"] == "activate_opportunity":
        from . import opportunity_cards
        from .models import Opportunity
        item = session.get(Opportunity, int(args["opportunity_id"]))
        if item is None:
            raise ValueError("That opportunity no longer exists.")
        opportunity_cards.activate(session, item, args.get("quest_id"))
    else:
        # Saying "approved" without doing anything is worse than refusing.
        raise ValueError("This proposal has to be approved from its card.")


from . import crew_actions  # noqa: E402  (registers goal, commitment, invoice and handoff actions)

crew_actions.register(EXTRA_BUILDERS, EXTRA_APPLIERS)
