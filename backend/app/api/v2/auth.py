"""Device tokens for the iPhone app: pairing creates one, and every /api/v2 route checks it."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request
from sqlmodel import Session, select

from ...models import Device
from ..common import session_dep

TOUCH_EVERY = timedelta(minutes=5)  # how often last_seen_at is written, so reads stay cheap


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_token() -> str:
    return secrets.token_urlsafe(32)


def _aware(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def require_device(request: Request, session: Session = Depends(session_dep)) -> Device:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(401, "Pair this device first", headers={"WWW-Authenticate": "Bearer"})
    device = session.exec(select(Device).where(Device.token_hash == hash_token(token.strip()))).first()
    if device is None or device.revoked:
        raise HTTPException(401, "This device is not paired", headers={"WWW-Authenticate": "Bearer"})
    now = datetime.now(timezone.utc)
    if device.last_seen_at is None or now - _aware(device.last_seen_at) > TOUCH_EVERY:
        device.last_seen_at = now
        session.add(device)
        session.commit()
        session.refresh(device)
    return device
