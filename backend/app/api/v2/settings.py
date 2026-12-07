"""App-wide Settings for the iPhone app (catch-up slice C): AI spending (read only), ship status,
the notification budget and quiet hours, and export everything.

The Claude caps are shown, never changed, from here: they live in the Mac's .env.
"""
import json
import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlmodel import Session

from ... import deep_reasoning, export, notifications
from ..common import session_dep
from .auth import require_device

router = APIRouter(dependencies=[Depends(require_device)])
WARN_FROM = 0.8
HOURS = re.compile(r"^([01]\d|2[0-3]):[0-5]\d-([01]\d|2[0-3]):[0-5]\d$")


def _ai(session: Session) -> dict:
    usage = deep_reasoning.usage_status(session)
    spent = usage["month_spend_usd"]
    cap = usage["month_spend_limit_usd"]
    shares = [spent / cap if cap else 0,
              usage["today_calls"] / usage["today_limit"] if usage["today_limit"] else 0,
              usage["month_calls"] / usage["month_call_limit"] if usage["month_call_limit"] else 0]
    share = max(shares)
    return {
        "configured": usage["configured"],
        "today_calls": usage["today_calls"],
        "today_limit": usage["today_limit"],
        "month_calls": usage["month_calls"],
        "month_call_limit": usage["month_call_limit"],
        "month_spend_cents": round(spent * 100),
        "month_spend_limit_cents": round(cap * 100),
        "share": round(share, 3),
        "warning": None if share < WARN_FROM else (
            "At the cap: Claude is off until it resets. Local models carry on." if share >= 1
            else f"{round(share * 100)}% of a cap used. Local models take over when it's reached."),
        "resets_at": usage["resets_at"],
    }


def _notifications(session: Session) -> dict:
    row = notifications.settings_for(session)
    return {"enabled": row.enabled, "max_per_day": row.max_per_day, "quiet_hours": row.quiet_hours}


@router.get("/api/v2/settings")
def settings_screen(session: Session = Depends(session_dep)) -> dict:
    return {
        "ship": {"answered_at": datetime.now(timezone.utc).isoformat(timespec="seconds")},
        "ai": _ai(session),
        "notifications": _notifications(session),
    }


class NotificationChange(BaseModel):
    enabled: bool | None = None
    max_per_day: int | None = Field(default=None, ge=1, le=20)
    quiet_hours: str | None = None


@router.put("/api/v2/settings/notifications")
def change_notifications(change: NotificationChange, session: Session = Depends(session_dep)) -> dict:
    changes = change.model_dump(exclude_none=True)
    if "quiet_hours" in changes:
        changes["quiet_hours"] = changes["quiet_hours"].replace(" ", "")
        if not HOURS.match(changes["quiet_hours"]):
            raise HTTPException(422, "Quiet hours look like 22:00-08:00.")
    notifications.update_settings(session, changes)
    return _notifications(session)


@router.get("/api/v2/export")
def export_everything(session: Session = Depends(session_dep)) -> Response:
    body = json.dumps(export.everything(session), default=str, ensure_ascii=False, indent=1)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return Response(body, media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="starship-export-{stamp}.json"'})
