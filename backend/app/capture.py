"""Send a link or call-out to Starship from outside the app, such as a Siri Shortcut in the iPhone Share Sheet."""
import hashlib
import hmac
import logging
import re
import secrets
from uuid import uuid4

from sqlmodel import Session, select

from . import notifications, opportunity_service, tools
from .db import engine
from .models import Nudge, Opportunity

log = logging.getLogger(__name__)
URL = re.compile(r"https?://\S+")


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_token(session: Session) -> str:
    """Only a hash is stored, so the key can be shown once and never read back."""
    token = "ss_" + secrets.token_urlsafe(32)
    settings = notifications.settings_for(session)
    settings.capture_token_hash = _hash(token)
    session.add(settings)
    session.commit()
    return token


def revoke(session: Session) -> None:
    settings = notifications.settings_for(session)
    settings.capture_token_hash = ""
    session.add(settings)
    session.commit()


def enabled(session: Session) -> bool:
    return bool(notifications.settings_for(session).capture_token_hash)


def token_valid(session: Session, token: str) -> bool:
    stored = notifications.settings_for(session).capture_token_hash
    return bool(stored and token) and hmac.compare_digest(stored, _hash(token))


def split_input(url: str, text: str) -> tuple[str, str]:
    """The Share Sheet hands over a link, some text, or both in one string."""
    url, text = (url or "").strip(), (text or "").strip()
    if not url:
        found = URL.search(text)
        if found:
            url = found.group(0).rstrip(".,)")
            if text == found.group(0):
                text = ""
    return url[:2000], text[:14000]


def _notify(session: Session, title: str, message: str, key: str) -> int | None:
    nudge = Nudge(title=title, message=message, kind="opportunity", source_key=key)
    session.add(nudge)
    session.commit()
    session.refresh(nudge)
    return nudge.id


async def process(url: str, text: str, session: Session | None = None) -> int | None:
    """Read what was shared and file it in New, then say what happened. Returns the notification id."""
    if session is not None:
        return await _process(session, url, text)
    with Session(engine) as own:
        nudge_id = await _process(own, url, text)
    if nudge_id:
        await notifications.deliver_nudge(nudge_id)
    return nudge_id


async def _process(session: Session, url: str, text: str) -> int | None:
    fallback_key = f"capture-failed-{uuid4().hex}"
    if url:
        existing = session.exec(select(Opportunity).where(Opportunity.source_url == url)).first()
        if existing:
            return _notify(session, f"Already in your pipeline: {existing.title}", "That link is already saved, so I haven't added it again.", fallback_key)
    try:
        draft = await opportunity_service.extract_opportunity(session, url, text)
    except Exception as exc:
        session.rollback()
        log.warning("Shared item could not be read (%s)", type(exc).__name__)
        reason = str(exc) if isinstance(exc, ValueError) else "The crew's model wasn't available."
        return _notify(session, "I couldn't read what you shared",
                       f"{reason} Try Opportunities → Extract, and paste the text.\n\n{url or text[:300]}", fallback_key)
    title = draft.get("title") or (url or text)[:120]
    duplicate = session.exec(select(Opportunity).where(Opportunity.title == title)).first()
    if duplicate:
        return _notify(session, f"Already in your pipeline: {duplicate.title}", "Something with this title is already saved, so I haven't added it again.", fallback_key)
    saved = tools.create_opportunity(session, Opportunity(**{**draft, "title": title, "source_url": draft.get("source_url") or url, "pipeline_stage": "new"}))
    closes = f" Closes {saved.deadline:%a %d %b}." if saved.deadline else ""
    return _notify(session, f"Added to your pipeline: {saved.title}", f"{saved.description[:240]}{closes}\n\nIt's in New, ready for you to check.",
                   f"capture-{saved.id}-{uuid4().hex[:6]}")
