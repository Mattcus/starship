"""Pair, list and revoke iPhones (decision D6)."""
import hmac
import os
import time
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from ... import runtime
from ...models import Device
from ..common import session_dep
from .auth import hash_token, new_token, require_device

pairing_router = APIRouter()
router = APIRouter(dependencies=[Depends(require_device)])

_pair_failures: dict[str, list[float]] = {}
PAIR_MAX_FAILURES = 5
PAIR_WINDOW_SECONDS = 15 * 60


class PairRequest(BaseModel):
    password: str
    name: str = Field(default="iPhone", min_length=1, max_length=120)


def _utc(value: datetime | None) -> str | None:
    if value is None:
        return None
    return (value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)).isoformat()


def _device_json(device: Device, current: Device | None = None) -> dict:
    return {"id": device.id, "name": device.name, "created_at": _utc(device.created_at), "last_seen_at": _utc(device.last_seen_at),
            "revoked": device.revoked, "this_device": bool(current and current.id == device.id)}


@pairing_router.post("/api/v2/devices/pair", status_code=201)
def pair(body: PairRequest, request: Request, session: Session = Depends(session_dep)) -> dict:
    """Swap the app password for a long-lived device token. The token is shown once; only its hash is kept."""
    client = request.client.host if request.client else "unknown"
    now = time.monotonic()
    recent = [moment for moment in _pair_failures.get(client, []) if now - moment < PAIR_WINDOW_SECONDS]
    if len(recent) >= PAIR_MAX_FAILURES:
        _pair_failures[client] = recent
        raise HTTPException(429, "Too many pairing attempts. Wait 15 minutes and try again.")
    expected = os.getenv("APP_PASSWORD", "")
    if not expected and not runtime.preview_mode():
        # Without a password anyone on the network could pair; only the private preview allows that.
        raise HTTPException(503, "Set APP_PASSWORD on the server before pairing a device.")
    if expected and not hmac.compare_digest(body.password.encode("utf-8"), expected.encode("utf-8")):
        _pair_failures[client] = [*recent, now]
        raise HTTPException(401, "Incorrect password")
    _pair_failures.pop(client, None)
    token = new_token()
    device = Device(name=body.name.strip(), token_hash=hash_token(token))
    session.add(device)
    session.commit()
    session.refresh(device)
    return {"token": token, "device": _device_json(device, device)}


@router.get("/api/v2/devices")
def list_devices(session: Session = Depends(session_dep), current: Device = Depends(require_device)) -> list[dict]:
    rows = session.exec(select(Device).order_by(Device.created_at.desc())).all()
    return [_device_json(row, current) for row in rows]


@router.delete("/api/v2/devices/{device_id}", status_code=204)
def revoke_device(device_id: int, session: Session = Depends(session_dep)) -> None:
    """Revoke a device. The row stays (marked revoked) so the list keeps a record of it."""
    device = session.get(Device, device_id)
    if device is None:
        raise HTTPException(404, "Device not found")
    device.revoked = True
    session.add(device)
    session.commit()
