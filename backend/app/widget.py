"""A home screen widget for the iPhone, through the Scriptable app. It reads a small summary with its own key."""
import hashlib
import hmac
import json
import secrets
import subprocess
from datetime import date, datetime, timezone
from pathlib import Path

from sqlmodel import Session

from . import crew_life, execution, notifications
from .api.progress import money_summary
from .api.today import _pending_approvals

SCRIPT = Path(__file__).with_name("widget_script.js")
UP_NEXT = 3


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


def summary(session: Session) -> dict:
    """Only what a glance needs. The widget can sit on a lock screen, so nothing private beyond titles."""
    today = crew_life.local_today(session)
    steps = execution.next_steps(session)
    focus = steps.get("work_suggestion") or steps.get("immediate_next")
    later = [item for item in steps.get("items", []) if not focus or item.get("title") != focus.get("title")][:UP_NEXT]
    money = money_summary(session)
    return {
        "objective": {"title": focus["title"], "detail": focus.get("detail", "")} if focus else None,
        "up_next": [{"title": item["title"], "when": _when(item.get("date"), today)} for item in later],
        "free_minutes_today": steps.get("available_work_minutes_today"),
        "money": {"this_month_cents": money["this_month_cents"], "target_cents": money["target_cents"]},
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
