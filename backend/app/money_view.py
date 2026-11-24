"""The big money tally and everything behind it: by month, by quest and by kind of payment."""
from __future__ import annotations

from datetime import date

from sqlmodel import Session, select

from . import crew_life, path, quests
from .models import Invoice, Project, ReceivedIncome

KINDS = {"payment": "Payments", "deposit": "Deposits", "milestone": "Milestones", "royalty": "Royalties",
         "product_sale": "Product sales", "other": "Other"}


def _receipt(row: ReceivedIncome, titles: dict[int, str]) -> dict:
    return {"id": row.id, "quest_id": row.project_id, "quest_title": titles.get(row.project_id, "Deleted quest"),
            "amount_cents": row.amount_cents, "received_on": row.received_on.isoformat(), "kind": row.receipt_type,
            "kind_label": KINDS.get(row.receipt_type, "Other")[:-1] if row.receipt_type != "product_sale" else "Product sale", "note": row.note}


def tally(session: Session) -> dict:
    today = crew_life.local_today(session)
    log = quests.Log(session)
    titles = {quest_id: quest.title for quest_id, quest in log.quests.items()}
    titles.update({project.id: project.title for project in session.exec(select(Project)).all()})
    history = path.history(session, today)
    start = date.fromisoformat(history[0]["month"] + "-01")
    receipts = list(session.exec(select(ReceivedIncome).where(ReceivedIncome.received_on >= start)
                                 .order_by(ReceivedIncome.received_on.desc(), ReceivedIncome.id.desc())).all())

    months = []
    for row in history:
        inside = [_receipt(item, titles) for item in receipts if item.received_on.strftime("%Y-%m") == row["month"]]
        months.append({**row, "receipts": inside})

    # Each quest's own earnings, then rolled up so a main quest shows everything inside it.
    own: dict[int, int] = {}
    for item in receipts:
        own[item.project_id] = own.get(item.project_id, 0) + item.amount_cents
    lifetime: dict[int, int] = {}
    for item in session.exec(select(ReceivedIncome)).all():
        lifetime[item.project_id] = lifetime.get(item.project_id, 0) + item.amount_cents
    month_start = today.replace(day=1)
    by_quest = []
    for quest in log.quests.values():
        ids = [row.id for row in log.subtree(quest.id)]
        year = sum(own.get(quest_id, 0) for quest_id in ids)
        if not year and not quest.target_cents:
            continue
        target = None
        if quest.target_cents:
            monthly = quest.target_period == "monthly"
            towards = (sum(item.amount_cents for item in receipts if item.project_id in ids and item.received_on >= month_start) if monthly
                       else sum(lifetime.get(quest_id, 0) for quest_id in ids))
            target = {"cents": quest.target_cents, "monthly": monthly, "towards_cents": towards,
                      "percent": min(100, round(towards * 100 / quest.target_cents))}
        by_quest.append({"id": quest.id, "title": quest.title, "parent_id": quest.parent_id, "quest_type": quest.quest_type,
                         "status": quest.status, "year_cents": year, "own_cents": own.get(quest.id, 0), "target": target,
                         "inside": " › ".join(row.title for row in log.path(quest.id)[:-1])})
    by_quest.sort(key=lambda row: (-row["year_cents"], row["inside"].count("›") + bool(row["inside"]), row["title"].casefold()))

    by_kind: dict[str, int] = {}
    for item in receipts:
        by_kind[item.receipt_type] = by_kind.get(item.receipt_type, 0) + item.amount_cents
    entered = sum(row["entered_cents"] for row in history)

    invoices = list(session.exec(select(Invoice).where(Invoice.status == "sent")).all())
    total = sum(row["total_cents"] for row in history)
    return {
        "total_cents": total,
        "this_month_cents": history[-1]["total_cents"],
        "average_cents": round(total / len(history)),
        "months": months,
        "by_quest": by_quest,
        "by_kind": sorted(({"kind": kind, "label": KINDS.get(kind, "Other"), "cents": cents} for kind, cents in by_kind.items()),
                          key=lambda row: -row["cents"]) + ([{"kind": "entered", "label": "Entered as monthly totals", "cents": entered}] if entered else []),
        "owed": {"cents": sum(item.amount_cents for item in invoices), "count": len(invoices),
                 "overdue_cents": sum(item.amount_cents for item in invoices if item.due_on and item.due_on < today)},
        "payments": len(receipts),
    }
