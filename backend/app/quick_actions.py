"""One-tap responses to reminders, shared by notification buttons, the quick screen and the Inbox."""
import re
from datetime import datetime, timedelta, timezone

from sqlmodel import Session, select

from . import crew_life, tools
from .models import Commitment, Contact, Invoice, Nudge, Opportunity, ProjectTask

SNOOZE = {"id": "snooze", "label": "Later today"}
DISMISS = {"id": "dismiss", "label": "Got it"}
# Notification buttons only have room for two.
PUSH_BUTTONS = 2


def _source_id(nudge: Nudge, pattern: str) -> int | None:
    match = re.match(pattern, nudge.source_key or "")
    return int(match.group(1)) if match else None


def _open_commitments(session: Session) -> list[Commitment]:
    today = crew_life.local_today(session)
    return list(session.exec(select(Commitment).where(
        Commitment.status == "open", Commitment.for_date <= today, Commitment.for_date >= today - timedelta(days=3)
    ).order_by(Commitment.for_date, Commitment.id)).all())


def _specific(session: Session, nudge: Nudge) -> list[dict]:
    task_id = _source_id(nudge, r"^task-deadline-\d+-(\d+)-")
    if task_id:
        task = session.get(ProjectTask, task_id)
        return [{"id": "task_done", "label": "Done"}, {"id": "task_tomorrow", "label": "Move to tomorrow"}] if task and task.status != "done" else []
    opportunity_id = _source_id(nudge, r"^(?:opportunity-urgent|capture)-(\d+)")
    if opportunity_id:
        opportunity = session.get(Opportunity, opportunity_id)
        if opportunity and opportunity.pipeline_stage == "new":
            return [{"id": "opportunity_interested", "label": "Interested"}, {"id": "opportunity_decline", "label": "Not for me"}]
        return []
    invoice_id = _source_id(nudge, r"^follow-up-invoice-(\d+)-")
    if invoice_id:
        invoice = session.get(Invoice, invoice_id)
        return [{"id": "invoice_paid", "label": "It's been paid"}] if invoice and invoice.status == "sent" else []
    if _source_id(nudge, r"^follow-up-opportunity-(\d+)-"):
        return [{"id": "outcome_won", "label": "We got it"}, {"id": "outcome_rejected", "label": "Not successful"}, {"id": "outcome_no_reply", "label": "No reply"}]
    if _source_id(nudge, r"^follow-up-contact-(\d+)-"):
        return [{"id": "contact_reached", "label": "Just reached out"}]
    if nudge.kind == "crew_review":
        commitments = _open_commitments(session)
        if len(commitments) == 1:
            return [{"id": f"commitment_{commitments[0].id}_done", "label": "Done"},
                    {"id": f"commitment_{commitments[0].id}_tomorrow", "label": "Tomorrow"}]
    return []


def options(session: Session, nudge: Nudge) -> dict:
    commitments = _open_commitments(session) if nudge.kind == "crew_review" else []
    return {"id": nudge.id, "title": nudge.title, "message": nudge.message, "kind": nudge.kind, "status": nudge.status,
            "crew_member_id": nudge.crew_member_id,
            "actions": [*_specific(session, nudge), SNOOZE, DISMISS],
            "commitments": [{"id": item.id, "title": item.title, "for_date": item.for_date.isoformat()} for item in commitments]}


def has_specific_response(session: Session, nudge: Nudge) -> bool:
    return bool(_specific(session, nudge)) or (nudge.kind == "crew_review" and bool(_open_commitments(session)))


def push_buttons(session: Session, nudge: Nudge) -> list[dict]:
    """The buttons shown on the notification itself, on devices that support them."""
    specific = _specific(session, nudge)
    chosen = (specific or [SNOOZE, DISMISS])[:PUSH_BUTTONS]
    return [{"action": item["id"], "title": item["label"]} for item in chosen]


def _commitment(session: Session, nudge: Nudge, commitment_id: int, move: str) -> str:
    commitment = session.get(Commitment, commitment_id)
    if commitment is None:
        raise ValueError("That commitment no longer exists.")
    if move == "tomorrow":
        commitment.for_date = crew_life.local_today(session) + timedelta(days=1)
        message = f"Moved to tomorrow: {commitment.title}"
    elif move == "dropped":
        commitment.status = "dropped"
        message = f"Let go: {commitment.title}"
    elif move == "done":
        commitment.status = "done"
        if commitment.task_id:
            tools.update_project_task(session, commitment.task_id, {"status": "done"})
        message = f"Done: {commitment.title}"
    else:
        raise ValueError("Unknown response.")
    commitment.updated_at = datetime.now(timezone.utc)
    session.add(commitment)
    session.commit()
    if not _open_commitments(session):
        nudge.status = "acted"
    return message


def perform(session: Session, nudge: Nudge, action: str) -> dict:
    """Carry out one response. Raises ValueError if it no longer applies."""
    match = re.fullmatch(r"commitment_(\d+)_(done|tomorrow|dropped)", action)
    if match:
        message = _commitment(session, nudge, int(match.group(1)), match.group(2))
    elif action == "snooze":
        nudge.status, nudge.push_sent_at = "snoozed", None
        nudge.snoozed_until = datetime.now(timezone.utc) + timedelta(hours=3)
        message = "I'll remind you in three hours."
    elif action == "dismiss":
        nudge.status = "dismissed"
        message = "Cleared."
    else:
        message = _record_response(session, nudge, action)
        nudge.status = "acted"
    session.add(nudge)
    session.commit()
    session.refresh(nudge)
    return {"message": message, "options": options(session, nudge)}


def _record_response(session: Session, nudge: Nudge, action: str) -> str:
    if action in {"task_done", "task_tomorrow"}:
        task_id = _source_id(nudge, r"^task-deadline-\d+-(\d+)-")
        task = session.get(ProjectTask, task_id) if task_id else None
        if task is None:
            raise ValueError("That task no longer exists.")
        if action == "task_done":
            tools.update_project_task(session, task.id, {"status": "done"})
            return f"Done: {task.title}"
        tomorrow = crew_life.local_today(session) + timedelta(days=1)
        tools.update_project_task(session, task.id, {"due_date": tomorrow.isoformat()})
        return f"Moved to tomorrow: {task.title}"
    if action in {"opportunity_interested", "opportunity_decline", "opportunity_close"}:
        opportunity_id = _source_id(nudge, r"^(?:opportunity-urgent|capture|follow-up-opportunity)-(\d+)")
        opportunity = session.get(Opportunity, opportunity_id) if opportunity_id else None
        if opportunity is None:
            raise ValueError("That opportunity no longer exists.")
        stage = {"opportunity_interested": "interested", "opportunity_decline": "declined", "opportunity_close": "closed"}[action]
        tools.update_opportunity(session, opportunity.id, {"pipeline_stage": stage})
        return {"interested": f"Moved to Interested: {opportunity.title}", "declined": f"Declined: {opportunity.title}", "closed": f"Closed: {opportunity.title}"}[stage]
    if action in {"outcome_won", "outcome_rejected", "outcome_no_reply"}:
        from . import applications
        opportunity_id = _source_id(nudge, r"^follow-up-opportunity-(\d+)")
        opportunity = session.get(Opportunity, opportunity_id) if opportunity_id else None
        if opportunity is None:
            raise ValueError("That opportunity no longer exists.")
        outcome = action.removeprefix("outcome_")
        applications.record_outcome(session, opportunity, outcome, crew_life.local_today(session))
        return f"Saved: {applications.OUTCOMES[outcome]} for {opportunity.title}" + (". Add what it's worth on the opportunity." if outcome == "won" else "")
    if action == "invoice_paid":
        from .api.progress import InvoicePaidRequest, mark_invoice_paid
        invoice_id = _source_id(nudge, r"^follow-up-invoice-(\d+)-")
        if invoice_id is None:
            raise ValueError("That invoice no longer exists.")
        mark_invoice_paid(invoice_id, InvoicePaidRequest(received_on=crew_life.local_today(session)), session)
        return "Marked paid and logged as income."
    if action == "contact_reached":
        contact_id = _source_id(nudge, r"^follow-up-contact-(\d+)-")
        contact = session.get(Contact, contact_id) if contact_id else None
        if contact is None:
            raise ValueError("That contact no longer exists.")
        contact.last_contacted = datetime.now(timezone.utc)
        session.add(contact)
        return f"Logged: you reached out to {contact.name}."
    raise ValueError("Unknown response.")
