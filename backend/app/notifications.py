"""In-app nudges and private Web Push delivery."""
import asyncio
import base64
import json
import logging
import os
from time import monotonic
from uuid import uuid4
import re
from datetime import datetime, time, timedelta, timezone

from sqlmodel import Session, select

from .db import engine
from .runtime import preview_mode
from .models import CrewMember, NotificationSettings, Nudge, PushSubscription

log = logging.getLogger(__name__)
_active_devices: dict[str, float] = {}
_ACTIVE_DEVICE_TTL_SECONDS = 30


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def settings_for(session: Session) -> NotificationSettings:
    settings = session.get(NotificationSettings, 1)
    if settings is None:
        settings = NotificationSettings()
        session.add(settings)
        session.commit()
        session.refresh(settings)
    return settings


def _vapid_settings(session: Session) -> NotificationSettings:
    settings = settings_for(session)
    if not settings.vapid_private_key:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ec

        key = ec.generate_private_key(ec.SECP256R1())
        private_pem = key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ).decode("ascii")
        public_bytes = key.public_key().public_bytes(
            serialization.Encoding.X962,
            serialization.PublicFormat.UncompressedPoint,
        )
        settings.vapid_private_key = private_pem
        settings.vapid_public_key = base64.urlsafe_b64encode(public_bytes).rstrip(b"=").decode("ascii")
        session.add(settings)
        session.commit()
        session.refresh(settings)
    return settings


def public_vapid_key(session: Session) -> str:
    return _vapid_settings(session).vapid_public_key


def save_subscription(session: Session, subscription: dict) -> PushSubscription:
    endpoint = subscription.get("endpoint", "")
    if not isinstance(endpoint, str) or not endpoint.startswith("https://"):
        raise ValueError("Push subscription endpoint must use HTTPS.")
    keys = subscription.get("keys")
    if not isinstance(keys, dict) or not keys.get("p256dh") or not keys.get("auth"):
        raise ValueError("Push subscription is missing its encryption keys.")
    existing = session.exec(select(PushSubscription).where(PushSubscription.endpoint == endpoint)).first()
    if existing is None:
        existing = PushSubscription(endpoint=endpoint, subscription_json=json.dumps(subscription))
    else:
        existing.subscription_json = json.dumps(subscription)
    session.add(existing)
    session.commit()
    session.refresh(existing)
    return existing


def remove_subscription(session: Session, endpoint: str) -> bool:
    existing = session.exec(select(PushSubscription).where(PushSubscription.endpoint == endpoint)).first()
    if existing is None:
        return False
    session.delete(existing)
    session.commit()
    return True


def set_device_active(session: Session, endpoint: str, active: bool) -> bool:
    """Track whether a subscribed app is foregrounded, in process memory."""
    subscription = session.exec(select(PushSubscription).where(PushSubscription.endpoint == endpoint)).first()
    if subscription is None:
        return False
    if active:
        _active_devices[endpoint] = monotonic()
    else:
        _active_devices.pop(endpoint, None)
    return True


def push_status(session: Session) -> dict:
    settings = settings_for(session)
    count = len(session.exec(select(PushSubscription)).all())
    return {"enabled": settings.enabled, "quiet_hours": settings.quiet_hours,
            "timezone": settings.timezone, "max_per_day": settings.max_per_day,
            "devices": count, "configured": bool(settings.vapid_public_key)}


def update_settings(session: Session, changes: dict) -> NotificationSettings:
    settings = settings_for(session)
    for field in ("enabled", "quiet_hours", "timezone", "max_per_day"):
        if field in changes:
            setattr(settings, field, changes[field])
    settings.max_per_day = max(1, min(int(settings.max_per_day), 20))
    session.add(settings)
    session.commit()
    session.refresh(settings)
    return settings


def _is_quiet_hours(now: datetime, quiet_hours: str, timezone_name: str) -> bool:
    try:
        from zoneinfo import ZoneInfo
        local = now.astimezone(ZoneInfo(timezone_name))
        start_text, end_text = quiet_hours.split("-", 1)
        start, end = time.fromisoformat(start_text.strip()), time.fromisoformat(end_text.strip())
        current = local.timetz().replace(tzinfo=None)
        return start <= current < end if start < end else current >= start or current < end
    except (ValueError, TypeError):
        return False


def _send_one(subscription: PushSubscription, payload: dict, private_key: str) -> tuple[bool, bool, str | None]:
    if preview_mode():
        return False, False, "Preview mode: push delivery is disabled."
    from pywebpush import WebPushException, webpush
    from py_vapid import Vapid

    try:
        vapid_key = Vapid.from_pem(private_key.encode("ascii"))
        webpush(
            subscription_info=json.loads(subscription.subscription_json),
            data=json.dumps(payload),
            vapid_private_key=vapid_key,
            # Apple rejects localhost mailto subjects with 403 BadJwtToken.
            # Use the app's externally reachable HTTPS URL (or a real contact
            # mailto URI supplied by the operator) as the VAPID subject.
            vapid_claims={"sub": os.getenv("VAPID_SUBJECT", "https://starship.local")},
            timeout=8,
        )
        return True, False, None
    except WebPushException as exc:
        response = getattr(exc, "response", None)
        status = getattr(response, "status_code", None)
        if status in (404, 410):
            return False, True, "The push service says this device subscription has expired. Disconnect and enable this device again."
        if status is not None:
            log.warning("Web Push service returned HTTP %s", status)
            if status in (401, 403):
                reason = ""
                try:
                    response_body = response.json()
                    provider_reason = response_body.get("reason") if isinstance(response_body, dict) else None
                    if isinstance(provider_reason, str) and provider_reason.replace("_", "").isalnum():
                        reason = f" Provider reason: {provider_reason}."
                except Exception:
                    pass
                return False, False, f"The push service rejected the VAPID credentials (HTTP {status}).{reason} Check VAPID_SUBJECT and restart the backend."
            return False, False, f"The push service returned HTTP {status}."
        log.warning("Web Push request failed (%s)", type(exc).__name__)
        return False, False, "Could not reach the push service. Check that the Mac mini has internet access."
    except Exception as exc:
        # Never include exception text here: HTTP client errors can contain the
        # subscription endpoint, which acts like a private delivery token.
        log.warning("Web Push setup or delivery failed (%s)", type(exc).__name__)
        if type(exc).__name__ == "VapidException":
            return False, False, "VAPID_SUBJECT must be a mailto address or an HTTPS host URL without a trailing slash. Check backend/.env, then restart the backend."
        return False, False, f"Push setup failed ({type(exc).__name__}). Restart the backend to load the latest settings."


_SECTION_BY_KIND = {
    "opportunity": "Opportunities", "opportunity_urgent": "Opportunities",
    "calendar_event": "Calendar", "daily_briefing": "Briefings", "weekly_review": "Week", "huddle": "Chat",
}
# Reminders that are no longer useful once this old are never pushed late.
_PUSH_MAX_AGE = {"calendar_event": timedelta(hours=2)}
_DEFAULT_PUSH_MAX_AGE = timedelta(hours=24)


def nudge_url(nudge: Nudge) -> str:
    """Open the record a notification is about rather than always the inbox."""
    project = re.match(r"^(?:deadline|task-deadline)-(\d+)-", nudge.source_key or "")
    if project:
        return f"/?project={project.group(1)}"
    if nudge.kind in {"crew_review", "follow_up", "crew_chat"} and nudge.crew_member_id:
        return f"/?section=Chat&member={nudge.crew_member_id}"
    section = _SECTION_BY_KIND.get(nudge.kind, "Inbox")
    return f"/?section={section}"


def chat_notification_payload(title: str, body: str, url: str) -> dict:
    """Build a compact push payload that previews the actual crew reply."""
    preview = " ".join((body or "").split())[:240]
    return {
        "title": title,
        "body": preview or "Your crew's response is ready. Tap to read it.",
        "url": url,
        "tag": f"starship-chat-{uuid4().hex}",
    }


async def deliver_chat_reply(title: str, url: str, *, body: str = "", crew_member_id: int | None = None) -> int:
    """Notify only subscribed devices whose Starship app is in the background."""
    with Session(engine) as session:
        settings = settings_for(session)
        now = utcnow()
        if not settings.enabled or _is_quiet_hours(now, settings.quiet_hours, settings.timezone):
            return 0
        if crew_member_id is not None:
            member = session.get(CrewMember, crew_member_id)
            if member and _is_quiet_hours(now, member.quiet_hours, settings.timezone):
                return 0
        subscriptions = [
            sub for sub in session.exec(select(PushSubscription)).all()
            if monotonic() - _active_devices.get(sub.endpoint, 0) >= _ACTIVE_DEVICE_TTL_SECONDS
        ]
        private_key = settings.vapid_private_key
    if not private_key or not subscriptions:
        return 0
    payload = chat_notification_payload(title, body, url)
    async def send_with_retry(subscription: PushSubscription):
        result = await asyncio.to_thread(_send_one, subscription, payload, private_key)
        error = result[2] if isinstance(result, tuple) and len(result) > 2 else None
        transient = bool(error and (error.startswith("Could not reach the push service") or
                                    (error.startswith("The push service returned HTTP ") and
                                     error.rsplit(" ", 1)[-1].rstrip(".").isdigit() and
                                     500 <= int(error.rsplit(" ", 1)[-1].rstrip(".")) < 600)))
        if not result[0] and not result[1] and transient:
            await asyncio.sleep(1)
            result = await asyncio.to_thread(_send_one, subscription, payload, private_key)
        return result

    outcomes = await asyncio.gather(*(send_with_retry(subscription) for subscription in subscriptions), return_exceptions=True)
    for outcome in outcomes:
        if isinstance(outcome, Exception):
            log.warning("Web Push chat delivery failed (%s)", type(outcome).__name__)
    sent = sum(isinstance(result, tuple) and result[0] for result in outcomes)
    dead_ids = [sub.id for sub, result in zip(subscriptions, outcomes) if isinstance(result, tuple) and result[1]]
    if dead_ids:
        with Session(engine) as session:
            for subscription_id in dead_ids:
                stale = session.get(PushSubscription, subscription_id)
                if stale:
                    _active_devices.pop(stale.endpoint, None)
                    session.delete(stale)
            session.commit()
    return sent


async def deliver_nudge_report(nudge_id: int, *, force: bool = False) -> dict:
    """Send one nudge and return safe diagnostics for the test-notification UI."""
    with Session(engine) as session:
        settings = settings_for(session)
        nudge = session.get(Nudge, nudge_id)
        if nudge is None or not settings.enabled:
            return {"delivered": 0, "devices": 0, "error": "Push notifications are disabled in Starship settings."}
        member = session.get(CrewMember, nudge.crew_member_id) if nudge.crew_member_id else None
        if member and _is_quiet_hours(utcnow(), member.quiet_hours, settings.timezone):
            return {"delivered": 0, "devices": 0, "error": "This crew member's quiet hours are active."}
        if not force:
            try:
                from zoneinfo import ZoneInfo
                local_now = utcnow().astimezone(ZoneInfo(settings.timezone))
            except Exception:
                local_now = utcnow()
            day_start = local_now.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
            already_sent = session.exec(select(Nudge).where(Nudge.push_sent_at >= day_start)).all()
            if len(already_sent) >= settings.max_per_day:
                return {"delivered": 0, "devices": 0, "error": "The daily push notification limit has been reached."}
        subscriptions = list(session.exec(select(PushSubscription)).all())
        private_key = settings.vapid_private_key
        from . import quick_actions
        url = nudge_url(nudge)
        # Tapping opens the one-tap screen when there's something to answer; iPhones have no notification buttons.
        if quick_actions.has_specific_response(session, nudge):
            url += f"{'&' if '?' in url else '?'}quick={nudge.id}"
        payload = {"title": nudge.title, "body": nudge.message, "url": url, "nudgeId": nudge.id,
                   "actions": quick_actions.push_buttons(session, nudge)}
    if not private_key or not subscriptions:
        return {"delivered": 0, "devices": len(subscriptions), "error": "No push subscription or VAPID key is configured. Reconnect this device."}
    outcomes = await asyncio.gather(*[
        asyncio.to_thread(_send_one, subscription, payload, private_key)
        for subscription in subscriptions
    ], return_exceptions=True)
    sent = sum(isinstance(result, tuple) and result[0] for result in outcomes)
    dead_ids = [sub.id for sub, result in zip(subscriptions, outcomes) if isinstance(result, tuple) and result[1]]
    errors = list(dict.fromkeys(
        result[2] for result in outcomes
        if isinstance(result, tuple) and result[2]
    ))
    with Session(engine) as session:
        current = session.get(Nudge, nudge_id)
        if current and sent:
            current.push_sent_at = utcnow()
            session.add(current)
        for subscription_id in dead_ids:
            stale = session.get(PushSubscription, subscription_id)
            if stale:
                session.delete(stale)
        session.commit()
    return {"delivered": sent, "devices": len(subscriptions), "error": errors[0] if errors and not sent else None}


async def deliver_nudge(nudge_id: int, *, force: bool = False) -> int:
    """Send one nudge, returning the number of devices reached."""
    result = await deliver_nudge_report(nudge_id, force=force)
    return result["delivered"]


async def deliver_pending() -> None:
    """Attempt push delivery for unread nudges; respects quiet hours in scheduler."""
    now = utcnow()
    with Session(engine) as session:
        rows = session.exec(select(Nudge).where(
            Nudge.status == "unread", Nudge.push_sent_at.is_(None), Nudge.kind != "crew_chat",
            Nudge.created_at >= now - _DEFAULT_PUSH_MAX_AGE,
        )).all()
        ids = [item.id for item in rows
               if now - (item.created_at if item.created_at.tzinfo else item.created_at.replace(tzinfo=timezone.utc))
               <= _PUSH_MAX_AGE.get(item.kind, _DEFAULT_PUSH_MAX_AGE)]
    for nudge_id in ids:
        if nudge_id is not None:
            await deliver_nudge(nudge_id)
