"""The Cook reads a meal photo (Phase 4, slice E).

- Marcus snaps or picks a photo; it's saved at once as a "suggested" meal log that doesn't count. The reading happens
  in the background, never while he waits.
- The home model goes first when it can read photos; otherwise one Claude call, inside the existing daily, monthly and
  US$ caps, never using the last CHAT_HEADROOM of today's calls and at most KITCHEN_PHOTO_DAILY_MAX a day.
- The guess (foods, portion, kJ and macros for the whole plate) fills the suggestion. Nothing counts until he accepts
  it, with a portion slider. Caps reached: it waits ("waiting") and is tried again later; he can log it by hand.
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import re
from datetime import datetime, timedelta, timezone

import httpx
from sqlmodel import Session, select

from . import crew_seats, deep_reasoning, wardrobe, wardrobe_tagging
from .db import engine
from .models import ClaudeUsage, MealLog, Room
from .runtime import preview_mode

log = logging.getLogger(__name__)

_running = asyncio.Lock()
ROOM = "kitchen"
MAX_ATTEMPTS = 3
CHAT_HEADROOM = 10
REASON = "kitchen photo"
INPUT_TOKEN_ESTIMATE = 2500
MAX_OUTPUT_TOKENS = 400
KEEP_TRYING_DAYS = 2  # an old photo nobody accepted isn't worth a call

TOOL = {
    "name": "read_meal",
    "description": "Estimate what is in the meal photo, for the whole plate as served.",
    "input_schema": {
        "type": "object",
        "properties": {
            "name": {"type": "string", "description": "Short plain name for the meal, e.g. 'Chicken stir-fry with rice'. At most 50 characters."},
            "items": {"type": "array", "maxItems": 8, "items": {"type": "object", "properties": {
                "name": {"type": "string"}, "grams": {"type": "number"}}, "required": ["name", "grams"]}},
            "grams": {"type": "number", "description": "Total weight of food on the plate."},
            "kj": {"type": "number", "description": "Total kilojoules (kJ, not calories)."},
            "protein_g": {"type": "number"},
            "carbs_g": {"type": "number"},
            "fat_g": {"type": "number"},
        },
        "required": ["name", "items", "grams", "kj", "protein_g", "carbs_g", "fat_g"],
    },
}


def _prompt() -> str:
    return ("You are the Cook on Marcus's ship in Melbourne, Australia, estimating a meal from one photo so he can log it. "
            "Name the meal, list the main foods with their weight in grams, and give totals for the whole plate as served: "
            "grams, kilojoules (kJ; 1 kcal = 4.184 kJ), protein, carbohydrate and fat in grams. Use ordinary Australian "
            "portions when you can't tell. Be realistic, not cautious. If you can't see food, still answer with your best "
            "guess and an empty name.")


def photo_dir():
    return wardrobe.media_dir() / "kitchen"


def enabled() -> bool:
    """Reading may run here. The preview server never calls a model."""
    return not preview_mode() and os.getenv("KITCHEN_AI_PHOTOS", "true").strip().lower() == "true"


def available() -> bool:
    return enabled() and (bool(os.getenv("ANTHROPIC_API_KEY")) or wardrobe_tagging._home_can_see)


# ---------------------------------------------------------------- the guess

def _number(value, high: float) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if 0 <= number <= high else None


def apply_guess(session: Session, row: MealLog, raw: dict, source: str) -> bool:
    """Fill the suggestion from a model's answer. Out-of-range numbers are refused. True if it's usable."""
    kj = _number(raw.get("kj"), 20000)
    if not kj:
        return False
    name = re.sub(r"\s+", " ", str(raw.get("name") or "")).strip()[:50]
    items = []
    for item in raw.get("items") or []:
        if isinstance(item, dict) and str(item.get("name") or "").strip():
            items.append({"name": str(item["name"]).strip()[:60], "grams": _number(item.get("grams"), 3000)})
    row.name = (name[0].upper() + name[1:]) if name else "Meal from a photo"
    row.kj = kj
    grams = _number(raw.get("grams"), 5000)
    row.grams = round(grams, 1) if grams else None
    for key in ("protein_g", "carbs_g", "fat_g"):
        setattr(row, key, _number(raw.get(key), 500) or 0)
    row.ai_items, row.ai_source, row.ai_state = json.dumps(items[:8]), source, "ready"
    session.add(row)
    session.commit()
    return True


async def ask_home(photo: bytes) -> tuple[dict | None, str]:
    found = await wardrobe_tagging._home_vision_model()
    if found is None:
        return None, ""
    base, model = found
    payload = {"model": model, "stream": False, "think": False, "format": TOOL["input_schema"],
               "messages": [{"role": "user", "content": _prompt() + "\nAnswer with the form as JSON only.",
                             "images": [base64.b64encode(photo).decode()]}]}
    try:
        async with httpx.AsyncClient(timeout=wardrobe_tagging._timeout()) as client:
            response = await client.post(f"{base}/api/chat", json=payload)
            response.raise_for_status()
        return wardrobe_tagging._parse((response.json().get("message") or {}).get("content", "")), f"ollama:{model}"
    except Exception as exc:
        log.info("Home model couldn't read a meal photo (%s)", type(exc).__name__)
        return None, ""


def _claude_budget(session: Session) -> str | None:
    """Why the Cook can't use Claude right now, or None. Crew chat keeps the last calls of each day."""
    if preview_mode() or not os.getenv("ANTHROPIC_API_KEY"):
        return "Claude isn't set up"
    status = deep_reasoning.usage_status(session)
    if status["today_calls"] >= status["today_limit"] - CHAT_HEADROOM:
        return "today's Claude calls are kept for crew chat"
    day_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    used = sum(1 for row in session.exec(select(ClaudeUsage).where(ClaudeUsage.reason == REASON)).all()
               if deep_reasoning._aware(row.created_at) >= day_start and row.status != "failed")
    if used >= deep_reasoning._setting_int("KITCHEN_PHOTO_DAILY_MAX", 10):
        return "today's photo share is used"
    return None


async def ask_claude(session: Session, photo: bytes, media_type: str, member_name: str) -> tuple[dict | None, str, str | None]:
    """One budgeted Claude call. Returns (answer, source, reason it was skipped)."""
    blocked = _claude_budget(session)
    if blocked:
        return None, "", blocked
    model = deep_reasoning.MODEL_DEFAULT
    reserve = 1.05 * (INPUT_TOKEN_ESTIMATE * deep_reasoning.INPUT_USD_PER_MILLION
                      + MAX_OUTPUT_TOKENS * deep_reasoning.OUTPUT_USD_PER_MILLION) / 1_000_000
    reservation, limit = deep_reasoning._reserve(session, member_name=member_name, reason=REASON, model=model,
                                                 reserve_usd=reserve)
    if reservation is None:
        return None, "", limit
    payload = {
        "model": model, "max_tokens": MAX_OUTPUT_TOKENS, "system": _prompt(), "tools": [TOOL],
        "tool_choice": {"type": "tool", "name": TOOL["name"]},
        "messages": [{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": base64.b64encode(photo).decode()}},
            {"type": "text", "text": "Estimate this meal by calling read_meal."},
        ]}],
    }
    try:
        async with httpx.AsyncClient(timeout=wardrobe_tagging._timeout()) as client:
            response = await client.post("https://api.anthropic.com/v1/messages", json=payload, headers={
                "x-api-key": os.getenv("ANTHROPIC_API_KEY", ""), "anthropic-version": "2023-06-01",
                "content-type": "application/json"})
            response.raise_for_status()
    except Exception as exc:
        billed = not isinstance(exc, httpx.HTTPStatusError)
        reservation.status = "uncertain" if billed else "failed"
        if not billed:
            reservation.reserved_usd = 0.0
        session.add(reservation)
        session.commit()
        log.warning("Claude couldn't read a meal photo (%s)", type(exc).__name__)
        return None, "", None
    data = response.json()
    usage = data.get("usage") or {}
    reservation.input_tokens, reservation.output_tokens = int(usage.get("input_tokens", 0)), int(usage.get("output_tokens", 0))
    reservation.cost_usd = (reservation.input_tokens * deep_reasoning.INPUT_USD_PER_MILLION
                            + reservation.output_tokens * deep_reasoning.OUTPUT_USD_PER_MILLION) / 1_000_000
    reservation.reserved_usd, reservation.status = 0.0, "succeeded"
    session.add(reservation)
    session.commit()
    blocks = data.get("content") or []
    answer = next((block.get("input") for block in blocks if block.get("type") == "tool_use"), None)
    if not isinstance(answer, dict):
        answer = wardrobe_tagging._parse("\n".join(block.get("text", "") for block in blocks if block.get("type") == "text"))
    return answer, "claude", None


# ---------------------------------------------------------------- running it

def queue(session: Session) -> list[MealLog]:
    since = datetime.now(timezone.utc) - timedelta(days=KEEP_TRYING_DAYS)
    rows = session.exec(select(MealLog).where(MealLog.status == "suggested", MealLog.archived.is_(False),
                                              MealLog.ai_state.in_(("reading", "waiting")), MealLog.photo != "",
                                              MealLog.ai_attempts < MAX_ATTEMPTS)
                        .order_by(MealLog.created_at)).all()
    return [row for row in rows if deep_reasoning._aware(row.created_at) >= since]


async def read_one(session: Session, row: MealLog) -> str:
    """Try to read one photo. Returns "ready", "nothing", "waiting" (caps; try later) or "gone"."""
    path = wardrobe.photo_path(row.photo, photo_dir())
    if path is None:
        row.ai_state, row.ai_attempts = "failed", MAX_ATTEMPTS
        session.add(row)
        session.commit()
        return "gone"
    photo = path.read_bytes()
    media_type = "image/png" if path.suffix == ".png" else "image/jpeg"
    answer, source = await ask_home(photo)
    if answer is None:
        room = session.get(Room, ROOM)
        member = crew_seats.member_for(session, room) if room else None
        answer, source, skipped = await ask_claude(session, photo, media_type, member.name if member else "Cook")
        if answer is None and skipped:
            session.refresh(row)
            if row.ai_state == "reading":
                row.ai_state = "waiting"
                session.add(row)
                session.commit()
            return "waiting"
    session.refresh(row)  # he may have logged it by hand or removed it meanwhile
    row.ai_attempts += 1
    if row.status != "suggested" or row.archived:
        session.add(row)
        session.commit()
        return "nothing"
    if answer is not None and apply_guess(session, row, answer, source):
        return "ready"
    row.ai_state = "failed" if row.ai_attempts >= MAX_ATTEMPTS else row.ai_state
    session.add(row)
    session.commit()
    return "nothing"


async def read_pending(limit: int = 3) -> int:
    if not enabled() or _running.locked():
        return 0
    done = 0
    async with _running:
        with Session(engine) as session:
            for row in queue(session)[:limit]:
                result = await read_one(session, row)
                if result == "waiting":
                    break
                done += result == "ready"
    return done


async def reading_job() -> None:
    try:
        count = await read_pending()
        if count:
            log.info("The Cook read %s meal photo%s", count, "" if count == 1 else "s")
    except Exception as exc:
        log.warning("Meal photo reading failed (%s)", type(exc).__name__)
