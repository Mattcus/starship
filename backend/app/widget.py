"""A home screen widget for the iPhone, through the Scriptable app. It reads a small summary with its own key."""
import hashlib
import hmac
import json
import secrets
import subprocess
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from sqlmodel import Session, select

from . import crew_life, execution, notifications, quests
from .models import ChatMessage, ChatThread, CrewMember, MissionStep, TeamChatMessage
from .api.progress import money_summary
from .api.today import _pending_approvals

SCRIPT = Path(__file__).with_name("widget_script.js")
UP_NEXT = 5


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_token(session: Session) -> str:
    """Only a hash is stored. Making a new key stops the old one working."""
    token = "sw_" + secrets.token_urlsafe(32)
    settings = notifications.settings_for(session)
    settings.widget_token_hash = _hash(token)
    settings.widget_last_used_at = None
    session.add(settings)
    session.commit()
    return token


def revoke(session: Session) -> None:
    settings = notifications.settings_for(session)
    settings.widget_token_hash = ""
    session.add(settings)
    session.commit()


def status(session: Session) -> dict:
    settings = notifications.settings_for(session)
    used = settings.widget_last_used_at
    return {"enabled": bool(settings.widget_token_hash), "last_used_at": used.replace(tzinfo=used.tzinfo or timezone.utc).isoformat() if used else None}


def token_valid(session: Session, token: str) -> bool:
    settings = notifications.settings_for(session)
    if not (settings.widget_token_hash and token and hmac.compare_digest(settings.widget_token_hash, _hash(token))):
        return False
    settings.widget_last_used_at = datetime.now(timezone.utc)
    session.add(settings)
    session.commit()
    return True


def _when(value: str | None, today: date) -> str:
    if not value:
        return ""
    day = date.fromisoformat(value)
    gap = (day - today).days
    return "Today" if gap <= 0 else "Tomorrow" if gap == 1 else f"{day:%a %-d %b}"


KIND_LABEL = {"calendar": "Event", "booked": "Booked", "deadline": "Due", "opportunity": "Closes", "opportunity_deadline": "Closes"}


def _aware(value: datetime | None) -> datetime | None:
    return value.replace(tzinfo=timezone.utc) if value and value.tzinfo is None else value


def _crew_waiting(session: Session) -> dict:
    """Who has messaged since Marcus last looked. Names only: the widget can sit on a lock screen."""
    since = datetime.now(timezone.utc) - timedelta(hours=48)
    names: list[str] = []
    for thread, member in session.exec(select(ChatThread, CrewMember).where(ChatThread.member_id == CrewMember.id)).all():
        read = max(_aware(thread.last_read_at) or since, since)
        if session.exec(select(ChatMessage.id).where(ChatMessage.thread_id == thread.id, ChatMessage.role == "assistant",
                                                     ChatMessage.created_at > read)).first():
            names.append(member.name)
    settings = notifications.settings_for(session)
    read = max(_aware(settings.team_chat_last_read_at) or since, since)
    main = [row.speaker for row in session.exec(select(TeamChatMessage).where(TeamChatMessage.role == "assistant",
                                                                             TeamChatMessage.created_at > read)).all()]
    for name in main:
        if name not in names and name not in {"The Crew", "The Bridge"}:
            names.append(name)
    return {"count": len(names), "names": names[:3]}


def _now(session: Session) -> dict | None:
    """What's happening right now, from the calendar. The widget leads with this when it's there."""
    from . import now
    try:
        found = now.context(session)
    except Exception:
        return None
    return {key: found[key] for key in ("mode", "headline", "primary", "secondary")}


def _top_suggestion(session: Session) -> dict | None:
    from . import suggestions
    try:
        found = suggestions.build(session)
    except Exception:
        return None
    return {"title": found[0]["title"], "kind": found[0]["kind"]} if found else None


def summary(session: Session) -> dict:
    """Only what a glance needs. The widget can sit on a lock screen, so nothing private beyond titles and names."""
    today = crew_life.local_today(session)
    plan = execution.next_steps(session)
    hero = quests.board(session, today).get("hero")
    focus = plan.get("work_suggestion") or plan.get("immediate_next")
    steps = list(session.exec(select(MissionStep).where(MissionStep.task_id == hero["mission_id"])).all()) if hero else []
    objective = ({"title": hero["title"], "detail": " · ".join(part for part in hero["detail"].split(" · ") if " steps done" not in part),
                  "quest": hero["quest_title"], "next_step": hero.get("next_step") or "", "ongoing": hero["kind"] == "ongoing", "status": hero["status"],
                  "steps_done": sum(step.done for step in steps), "steps_total": len(steps)} if hero else
                 {"title": focus["title"], "detail": focus.get("detail", ""), "quest": "", "next_step": "", "ongoing": False,
                  "steps_done": 0, "steps_total": 0} if focus else None)
    if hero:
        objective["steps"] = [step.title for step in sorted(steps, key=lambda step: (step.position, step.id or 0)) if not step.done][:3]
    after = quests.next_missions(session, today, skip={hero["mission_id"]} if hero else None, limit=7)
    coming = [item for item in plan.get("items", []) if item.get("kind") != "task" and (not objective or item.get("title") != objective["title"])]
    later = [{"title": item["title"], "when": _when(item.get("date"), today), "kind": KIND_LABEL.get(item.get("kind"), "")} for item in coming][:5]
    money = money_summary(session)
    months = [row["received_cents"] for row in money["months"]][-12:]
    biggest = max(months) if months and max(months) > 0 else 1
    return {
        "objective": objective,
        "up_next": later,
        "missions": after,
        "free_minutes_today": plan.get("available_work_minutes_today"),
        "money": {"this_month_cents": money["this_month_cents"], "target_cents": money["target_cents"],
                  "year_cents": sum(months), "bars": [round(value / biggest, 3) for value in months],
                  "owed_cents": money["outstanding_cents"]},
        "crew": _crew_waiting(session),
        "now": _now(session),
        "suggestion": _top_suggestion(session),
        "waiting": _pending_approvals(session),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }


def phone_address(origin: str) -> str:
    """The address the phone uses. Set up from the Mac itself, that's the Tailscale name rather than 127.0.0.1."""
    if ".ts.net" in origin:
        return origin.rstrip("/")
    try:
        found = json.loads(subprocess.run(["tailscale", "status", "--json"], capture_output=True, text=True, timeout=5).stdout)
        name = found["Self"]["DNSName"].rstrip(".")
        if name:
            return f"https://{name}"
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
        pass
    return origin.rstrip("/")


def script(address: str, token: str) -> str:
    return SCRIPT.read_text().replace("__ADDRESS__", json.dumps(address)).replace("__KEY__", json.dumps(token))
