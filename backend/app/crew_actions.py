"""Approval-gated actions for goals, commitments, invoices, opportunities (adding, shortlisting, parking) and crew handoffs."""
from datetime import date, datetime, timezone

from sqlmodel import Session, select

from .models import Commitment, CrewMember, Goal, Invoice, Opportunity, Project, TeamChatMessage

OPPORTUNITY_STAGES = {"new", "interested", "drafting", "applied", "follow_up"}
OPPORTUNITY_TYPES = {"grant", "job", "commission", "competition", "residency", "showcase", "festival", "publicity", "other"}
GOAL_AREAS = {"career", "creative", "financial", "wellbeing", "life"}
GOAL_FIELDS = {"title", "area", "why", "target_date", "metric_label", "target_value", "current_value", "tracks", "status"}

TOOLS = [
    {"type": "function", "function": {
        "name": "add_opportunity",
        "description": "Propose adding an opportunity (grant, job, program, call for entries) that Marcus pasted or described to the Opportunities pipeline. Use only details from the conversation.",
        "parameters": {"type": "object", "properties": {
            "title": {"type": "string"}, "organisation": {"type": "string"},
            "opportunity_type": {"type": "string", "enum": sorted(OPPORTUNITY_TYPES)},
            "deadline": {"type": ["string", "null"], "description": "Application closing date, YYYY-MM-DD"},
            "source_url": {"type": "string"}, "summary": {"type": "string", "description": "Two or three sentences: what it is and who can apply."},
            "pipeline_stage": {"type": "string", "enum": sorted(OPPORTUNITY_STAGES), "description": "Default interested"},
            "project_id": {"type": ["integer", "null"]},
        }, "required": ["title"], "additionalProperties": False},
    }},
    {"type": "function", "function": {
        "name": "plan_day",
        "description": ("Use when Marcus lays out what he's doing today or on a named day, usually several things across projects and events. "
                        "Turns it into one plan he approves at once, so don't also call other write tools. Use the project ids and calendar you were given. "
                        "Don't add a block for anything already on his calendar. Only add a block when he gave a time or there's an obvious free slot; otherwise make it a mission for that day."),
        "parameters": {"type": "object", "properties": {
            "reply": {"type": "string", "description": "One to three sentences to Marcus in your own voice: react to the day and flag anything tight, such as little time before leaving for a booked event."},
            "date": {"type": "string", "description": "The day being planned, YYYY-MM-DD"},
            "missions": {"type": "array", "description": "Things to do that day without a set time. Each becomes a mission due that day in its quest (project_id).", "items": {"type": "object", "properties": {
                "title": {"type": "string"}, "project_id": {"type": ["integer", "null"]}}, "required": ["title"], "additionalProperties": False}},
            "blocks": {"type": "array", "items": {"type": "object", "properties": {
                "title": {"type": "string"}, "start_at": {"type": "string", "description": "ISO 8601 with UTC offset"}, "end_at": {"type": "string"},
                "project_id": {"type": ["integer", "null"]}, "reason": {"type": "string"}}, "required": ["title", "start_at", "end_at"], "additionalProperties": False}},
            "project_notes": {"type": "array", "description": "News worth keeping on a project record, such as a change of direction.", "items": {"type": "object", "properties": {
                "project_id": {"type": "integer"}, "note": {"type": "string", "description": "The news itself; the date is added for you."}}, "required": ["project_id", "note"], "additionalProperties": False}},
            "warnings": {"type": "array", "items": {"type": "string"}, "description": "Anything that won't fit or needs a decision."},
        }, "required": ["reply", "date"], "additionalProperties": False},
    }},
    {"type": "function", "function": {
        "name": "record_invoice",
        "description": "Propose tracking money Marcus has invoiced or is owed (not yet received) for a project.",
        "parameters": {"type": "object", "properties": {
            "project_id": {"type": "integer"}, "title": {"type": "string"}, "amount": {"type": "number", "exclusiveMinimum": 0},
            "due_on": {"type": ["string", "null"]}, "issued_on": {"type": ["string", "null"]}, "note": {"type": "string"},
        }, "required": ["project_id", "title", "amount"], "additionalProperties": False},
    }},
    {"type": "function", "function": {
        "name": "move_opportunity",
        "description": ("Propose shortlisting an opportunity already in the pipeline, or parking it for now. Use the opportunity id you were given. "
                        "Marcus approves it. Parking needs a short reason; add revisit_on if it's worth another look later."),
        "parameters": {"type": "object", "properties": {
            "opportunity_id": {"type": "integer"},
            "to": {"type": "string", "enum": ["shortlisted", "parked"]},
            "reason": {"type": "string", "description": "One short sentence: why."},
            "revisit_on": {"type": ["string", "null"], "description": "When parked: a date to look again, YYYY-MM-DD"},
        }, "required": ["opportunity_id", "to", "reason"], "additionalProperties": False},
    }},
    {"type": "function", "function": {
        "name": "suggest_style_rule",
        "description": ("Stylist: propose changing one of the Wardrobe's style rules (how outfits are picked), for example comfort first or darker colours. "
                        "Use a rule key and value from the Wardrobe context you were given. Nothing changes until Marcus approves the card."),
        "parameters": {"type": "object", "properties": {
            "key": {"type": "string", "description": "The rule key, e.g. comfort_first, colour_mood, outer_below."},
            "value": {"description": "The new value: true/false, a number, or one of the listed choices."},
            "why": {"type": "string", "description": "One short sentence Marcus will see: why this helps."},
        }, "required": ["key", "value", "why"], "additionalProperties": False},
    }},
    {"type": "function", "function": {
        "name": "propose_training_plan",
        "description": ("Coach: propose Marcus's whole training plan, new or changed, as plain data. Ask first (a little at a time): goal, "
                        "days a week, gym or home, equipment, injuries. Starting weights he can lift comfortably for every rep; the Gym's "
                        "rules raise them. Days rotate in order. Nothing changes until Marcus approves the card."),
        "parameters": {"type": "object", "properties": {
            "name": {"type": "string"}, "goal": {"type": "string"},
            "days_per_week": {"type": "integer", "minimum": 1, "maximum": 7},
            "place": {"type": "string", "description": "The key of a place he trains, from the Gym context (gym, home, ...)."},
            "equipment": {"type": "array", "items": {"type": "string"}},
            "injuries": {"type": "string"},
            "why": {"type": "string", "description": "One short sentence Marcus will see: what this plan or change is for."},
            "days": {"type": "array", "minItems": 1, "maxItems": 7, "items": {"type": "object", "properties": {
                "key": {"type": "string", "description": "A, B, C..."}, "name": {"type": "string"},
                "kind": {"type": "string", "enum": ["strength", "run"]}, "minutes": {"type": "integer"},
                "outdoor": {"type": "boolean", "description": "Runs only: outside, so the weather is checked."},
                "distance_km": {"type": "number"},
                "place": {"type": "string", "description": "Optional: a place key if this day is somewhere else."},
                "exercises": {"type": "array", "items": {"type": "object", "properties": {
                    "name": {"type": "string"}, "sets": {"type": "integer"}, "reps": {"type": "integer"},
                    "weight_kg": {"type": "number", "description": "0 for bodyweight"},
                    "step_kg": {"type": "number", "description": "How much to add when he's ready; 0 for bodyweight"},
                    "rest_s": {"type": "integer"}}, "required": ["name", "sets", "reps"], "additionalProperties": False}},
            }, "required": ["name", "kind"], "additionalProperties": False}},
        }, "required": ["name", "days_per_week", "place", "days"], "additionalProperties": False},
    }},
    {"type": "function", "function": {
        "name": "suggest_content_idea",
        "description": ("Suggest one idea for something Marcus could post (Comms). It goes into his ideas inbox only if he accepts. "
                        "Base it on real work, projects or news you were given; never invent results or events."),
        "parameters": {"type": "object", "properties": {
            "title": {"type": "string", "description": "The idea in a few words."},
            "notes": {"type": "string", "description": "One or two sentences: the angle, and why now."},
            "side": {"type": "string", "enum": ["personal", "business"], "description": "Marcus personally, or Flammington Studios."},
        }, "required": ["title", "side"], "additionalProperties": False},
    }},
]

HANDOFF_TOOL = {"type": "function", "function": {
    "name": "bring_in_crew",
    "description": "Propose moving this conversation to Main Chat and bringing in one or more teammates whose expertise is needed. Write a short summary of the situation for them.",
    "parameters": {"type": "object", "properties": {
        "member_names": {"type": "array", "items": {"type": "string"}},
        "summary": {"type": "string", "description": "What the teammates need to know, in two or three sentences."},
    }, "required": ["member_names", "summary"], "additionalProperties": False},
}}

# Commitments and goals are retired (goals are quests now). Their actions stay so older cards still resolve.
WRITE_TOOLS = {tool["function"]["name"] for tool in TOOLS} | {"bring_in_crew", "set_commitment", "update_commitment", "create_goal", "update_goal"}


def _date(value) -> date | None:
    if value in (None, ""):
        return None
    return date.fromisoformat(str(value)[:10])


def _today(session: Session) -> date:
    from .crew_life import local_today
    return local_today(session)


def _build_set_commitment(session: Session, args: dict) -> dict:
    title = str(args.get("title", "")).strip()[:240]
    if not title:
        return {"error": "What should the commitment say?"}
    try:
        for_date = _date(args.get("for_date")) or _today(session)
    except ValueError:
        return {"error": "Use YYYY-MM-DD for the commitment date."}
    project_id = args.get("project_id")
    if project_id is not None and session.get(Project, int(project_id)) is None:
        project_id = None
    payload = {"title": title, "for_date": for_date.isoformat(), "project_id": project_id,
               "note": str(args.get("note", ""))[:500], "crew_member_id": args.get("crew_member_id")}
    when = "today" if for_date == _today(session) else for_date.strftime("%a %d %b")
    return {"summary": f"Commit to {when}: {title}", "action": {"tool": "set_commitment", "arguments": payload}}


def _apply_set_commitment(session: Session, args: dict) -> None:
    session.add(Commitment(title=args["title"], for_date=date.fromisoformat(args["for_date"]), project_id=args.get("project_id"),
                           crew_member_id=args.get("crew_member_id"), note=args.get("note", "")))
    session.commit()


def _build_update_commitment(session: Session, args: dict) -> dict:
    commitment = session.get(Commitment, int(args.get("commitment_id", 0)))
    status = str(args.get("status", ""))
    if commitment is None:
        return {"error": "I couldn't find that commitment."}
    if status not in {"open", "done", "missed", "dropped"}:
        return {"error": "Status must be open, done, missed or dropped."}
    payload = {"commitment_id": commitment.id, "status": status, "note": str(args.get("note", ""))[:500]}
    return {"summary": f"Mark commitment {status}: {commitment.title}", "action": {"tool": "update_commitment", "arguments": payload}}


def _apply_update_commitment(session: Session, args: dict) -> None:
    commitment = session.get(Commitment, int(args["commitment_id"]))
    if commitment is None:
        raise ValueError("The commitment no longer exists.")
    commitment.status = args["status"]
    if args.get("note"):
        commitment.note = args["note"]
    commitment.updated_at = datetime.now(timezone.utc)
    session.add(commitment)
    session.commit()


def _clean_goal_fields(raw: dict) -> dict:
    changes = {key: value for key, value in raw.items() if key in GOAL_FIELDS}
    if "area" in changes and changes["area"] not in GOAL_AREAS:
        changes["area"] = "life"
    if "target_date" in changes:
        changes["target_date"] = _date(changes["target_date"]).isoformat() if changes["target_date"] else None
    for key in ("target_value", "current_value"):
        if key in changes and changes[key] is not None:
            changes[key] = float(changes[key])
    return changes


def _build_create_goal(session: Session, args: dict) -> dict:
    try:
        fields = _clean_goal_fields(args)
    except ValueError:
        return {"error": "Use YYYY-MM-DD for the goal's target date."}
    if not str(fields.get("title", "")).strip():
        return {"error": "A goal needs a title."}
    fields.setdefault("area", "career")
    return {"summary": f"Add goal ({fields['area']}): {fields['title']}", "action": {"tool": "create_goal", "arguments": fields}}


def _apply_create_goal(session: Session, args: dict) -> None:
    data = dict(args)
    data["target_date"] = _date(data.get("target_date"))
    session.add(Goal(**data))
    session.commit()


def _build_update_goal(session: Session, args: dict) -> dict:
    goal = session.get(Goal, int(args.get("goal_id", 0)))
    if goal is None:
        return {"error": "I couldn't find that goal."}
    try:
        changes = _clean_goal_fields(args.get("changes") or {})
    except ValueError:
        return {"error": "Use YYYY-MM-DD for the goal's target date."}
    if not changes:
        return {"error": "No goal fields were provided."}
    return {"summary": f"Update goal: {goal.title}", "action": {"tool": "update_goal", "arguments": {"goal_id": goal.id, "changes": changes}}}


def _apply_update_goal(session: Session, args: dict) -> None:
    goal = session.get(Goal, int(args["goal_id"]))
    if goal is None:
        raise ValueError("The goal no longer exists.")
    for key, value in args["changes"].items():
        setattr(goal, key, _date(value) if key == "target_date" else value)
    goal.updated_at = datetime.now(timezone.utc)
    session.add(goal)
    session.commit()


def _build_record_invoice(session: Session, args: dict) -> dict:
    project = session.get(Project, int(args.get("project_id", 0) or 0))
    if project is None:
        return {"error": "Which project is this invoice for?"}
    try:
        amount = float(args.get("amount", 0))
        due_on, issued_on = _date(args.get("due_on")), _date(args.get("issued_on"))
    except (TypeError, ValueError):
        return {"error": "I need a valid amount and YYYY-MM-DD dates for the invoice."}
    if amount <= 0:
        return {"error": "The invoice amount must be greater than zero."}
    payload = {"project_id": project.id, "title": str(args.get("title") or f"Invoice for {project.title}")[:200],
               "amount": round(amount, 2), "due_on": due_on.isoformat() if due_on else None,
               "issued_on": issued_on.isoformat() if issued_on else None, "note": str(args.get("note", ""))[:500]}
    due = f", due {due_on.isoformat()}" if due_on else ""
    return {"summary": f"Track invoice ${amount:,.2f} for {project.title}{due}", "action": {"tool": "record_invoice", "arguments": payload}}


def _apply_record_invoice(session: Session, args: dict) -> None:
    if session.get(Project, int(args["project_id"])) is None:
        raise ValueError("The linked project no longer exists.")
    session.add(Invoice(project_id=int(args["project_id"]), title=args["title"], amount_cents=round(float(args["amount"]) * 100),
                        due_on=_date(args.get("due_on")), issued_on=_date(args.get("issued_on")), note=args.get("note", "")))
    session.commit()


def _build_add_opportunity(session: Session, args: dict) -> dict:
    title = str(args.get("title", "")).strip()[:240]
    if not title:
        return {"error": "What is the opportunity called?"}
    try:
        deadline = _date(args.get("deadline"))
    except ValueError:
        return {"error": "Use YYYY-MM-DD for the closing date."}
    existing = session.exec(select(Opportunity).where(Opportunity.title == title)).first()
    if existing is not None:
        return {"error": f"'{title}' is already in the pipeline (stage {existing.pipeline_stage})."}
    stage = args.get("pipeline_stage") if args.get("pipeline_stage") in OPPORTUNITY_STAGES else "interested"
    kind = args.get("opportunity_type") if args.get("opportunity_type") in OPPORTUNITY_TYPES else "other"
    project_id = args.get("project_id")
    if project_id is not None and session.get(Project, int(project_id)) is None:
        project_id = None
    payload = {"title": title, "organisation": str(args.get("organisation", ""))[:200], "opportunity_type": kind,
               "deadline": deadline.isoformat() if deadline else None, "source_url": str(args.get("source_url", ""))[:500],
               "description": str(args.get("summary", ""))[:2000], "pipeline_stage": stage, "project_id": project_id,
               "recommended_by": str(args.get("recommended_by", ""))[:80]}
    closes = f", closes {deadline:%d %b}" if deadline else ""
    return {"summary": f"Add opportunity to {stage.replace('_', ' ')}: {title}{closes}",
            "action": {"tool": "add_opportunity", "arguments": payload}}


def _apply_add_opportunity(session: Session, args: dict) -> None:
    from . import tools
    data = dict(args)
    data["deadline"] = _date(data.get("deadline"))
    tools.create_opportunity(session, Opportunity(**data))


def _build_move_opportunity(session: Session, args: dict) -> dict:
    try:
        item = session.get(Opportunity, int(args.get("opportunity_id")))
    except (TypeError, ValueError):
        item = None
    if item is None:
        return {"error": "That opportunity isn't in the pipeline. Use an id from the list you were given."}
    to = args.get("to")
    if to not in {"shortlisted", "parked"}:
        return {"error": "Choose shortlisted or parked."}
    reason = str(args.get("reason", "")).strip()[:300]
    try:
        revisit = _date(args.get("revisit_on")) if to == "parked" else None
    except ValueError:
        return {"error": "Use YYYY-MM-DD for the date to look again."}
    if to == "parked" and not reason:
        return {"error": "Say briefly why it's being parked."}
    if to == "shortlisted" and item.pipeline_stage == "interested":
        return {"error": f"'{item.title}' is already shortlisted."}
    payload = {"opportunity_id": item.id, "to": to, "reason": reason, "revisit_on": revisit.isoformat() if revisit else None}
    look_again = f", look again {revisit:%d %b}" if revisit else ""
    verb = "Shortlist" if to == "shortlisted" else "Park"
    return {"summary": f"{verb}: {item.title}{look_again}" + (f" — {reason}" if reason else ""),
            "action": {"tool": "move_opportunity", "arguments": payload}}


def _apply_move_opportunity(session: Session, args: dict) -> None:
    from . import applications, shuttle
    item = session.get(Opportunity, int(args["opportunity_id"]))
    if item is None:
        raise ValueError("That opportunity no longer exists.")
    if args["to"] == "shortlisted":
        shuttle.move(session, item, "shortlisted")
    else:
        applications.not_this_time(session, item, args.get("reason", ""), _date(args.get("revisit_on")))


def _build_suggest_content_idea(session: Session, args: dict) -> dict:
    title = str(args.get("title", "")).strip()[:200]
    if not title:
        return {"error": "Say what the idea is in a few words."}
    side = args.get("side") if args.get("side") in {"personal", "business"} else "personal"
    payload = {"title": title, "notes": str(args.get("notes", "")).strip()[:1000], "side": side,
               "suggested_by": str(args.get("created_by", "") or args.get("from_member", "")).strip()[:80]}
    return {"summary": f"Idea for Comms: {title}", "action": {"tool": "suggest_content_idea", "arguments": payload}}


def _apply_suggest_content_idea(session: Session, args: dict) -> None:
    from . import comms
    who = args.get("suggested_by") or "Clara"
    comms.add_idea(session, args["title"], args.get("notes", ""), args.get("side", "personal"), origin=f"crew:{who}"[:40],
                   source=f"crew:{who}"[:80])


def _build_suggest_style_rule(session: Session, args: dict) -> dict:
    from . import outfits
    key = str(args.get("key", "")).strip()
    try:
        value = outfits.check_rule(key, args.get("value"))
    except ValueError as exc:
        return {"error": str(exc)}
    label = outfits.RULES[key][1]
    shown = outfits.COLOUR_MOODS.get(value, value) if key == "colour_mood" else ("on" if value is True else "off" if value is False else value)
    payload = {"key": key, "value": value, "why": str(args.get("why", "")).strip()[:300],
               "suggested_by": str(args.get("created_by", "")).strip()[:80] or "Stylist"}
    return {"summary": f"Wardrobe: set {label} to {shown}", "action": {"tool": "suggest_style_rule", "arguments": payload}}


def _apply_suggest_style_rule(session: Session, args: dict) -> None:
    from . import outfits
    outfits.set_rule(session, args["key"], args["value"], set_by=args.get("suggested_by") or "Stylist", why=args.get("why", ""))


def _build_propose_training_plan(session: Session, args: dict) -> dict:
    from . import gym
    try:
        clean = gym.clean_plan(args)
    except ValueError as exc:
        return {"error": str(exc)}
    days = ", ".join(f"{day['key']} {day['name']}" for day in clean["days"])
    verb = "Change the training plan to" if gym.active_plan(session) else "New training plan:"
    payload = {**clean, "why": str(args.get("why", "")).strip()[:300], "written_by": str(args.get("created_by", "")).strip()[:80] or "Coach"}
    return {"summary": f"Gym: {verb} '{clean['name']}', {clean['days_per_week']} days a week ({days})",
            "action": {"tool": "propose_training_plan", "arguments": payload}}


def _apply_propose_training_plan(session: Session, args: dict) -> None:
    from . import gym
    gym.set_plan(session, args, written_by=args.get("written_by") or "Coach", source="crew")


def _build_plan_day(session: Session, args: dict) -> dict:
    from . import day_plan
    return day_plan.build(session, args)


def _build_bring_in_crew(session: Session, args: dict) -> dict:
    names = [str(name).strip() for name in args.get("member_names") or [] if str(name).strip()]
    crew = list(session.exec(select(CrewMember).where(CrewMember.active.is_(True))).all())
    invited = [member for member in crew if any(member.name.casefold() == name.casefold() for name in names)
               and member.id != args.get("from_member_id")]
    summary = str(args.get("summary", "")).strip()[:1200]
    if not invited:
        return {"error": "Name an active teammate to bring in."}
    if not summary:
        return {"error": "Write a short summary for your teammates first."}
    payload = {"member_ids": [member.id for member in invited], "summary": summary,
               "from_member_id": args.get("from_member_id"), "from_member": args.get("from_member", "")}
    return {"summary": f"Move this to Main Chat and bring in {', '.join(member.name for member in invited)}",
            "action": {"tool": "bring_in_crew", "arguments": payload}}


def _apply_bring_in_crew(session: Session, args: dict) -> None:
    names = [member.name for member in (session.get(CrewMember, member_id) for member_id in args["member_ids"]) if member]
    session.add(TeamChatMessage(role="assistant", speaker=args.get("from_member") or "The Crew", kind="handoff",
                                content=f"Bringing in {', '.join(names)}. {args['summary']}"))
    session.commit()


def register(builders: dict, appliers: dict) -> None:
    for name in ("set_commitment", "update_commitment", "create_goal", "update_goal", "record_invoice", "add_opportunity", "move_opportunity", "suggest_content_idea", "suggest_style_rule", "propose_training_plan", "bring_in_crew"):
        builders[name] = globals()[f"_build_{name}"]
        appliers[name] = globals()[f"_apply_{name}"]
    # The Library's level checklists: Iris writes them in one call (library.write_checklist), Marcus approves the card.
    from . import library
    builders[library.TOOL] = library.build_levels
    appliers[library.TOOL] = library.apply_levels
    # Plans write to iCloud, so day_plan.resolve applies them rather than an applier here.
    builders["plan_day"] = _build_plan_day
