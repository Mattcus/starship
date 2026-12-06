"""The Stylist tags clothes from their photos (Phase 3, slice B).

- Once per piece, in the background, never while Marcus waits. A piece qualifies when it has a photo, still needs
  tags, isn't removed, and hasn't been tried three times.
- The home model goes first when it can read photos (Ollama reports a "vision" capability). Otherwise one Claude
  call per piece, inside the existing daily, monthly and US$ caps. Tagging never uses the last
  CHAT_HEADROOM of today's Claude calls (crew chat keeps them) and at most WARDROBE_TAGGING_DAILY_MAX a day.
- Only empty fields are filled, and only with words from the Wardrobe's fixed lists. The result is "suggested":
  the outfit engine ignores it until Marcus accepts it or edits the piece himself.
- No AI, caps reached, or nothing usable: the piece stays "needs tags" and Marcus fills them in. Nothing waits on it.
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import re
from datetime import datetime, timezone

import httpx
from sqlmodel import Session, select

from . import crew_seats, deep_reasoning, wardrobe
from .db import engine
from .models import ClaudeUsage, Room, WardrobeItem
from .runtime import preview_mode

log = logging.getLogger(__name__)

_running = asyncio.Lock()
MAX_ATTEMPTS = 3
CHAT_HEADROOM = 10
REASON = "wardrobe tagging"
INPUT_TOKEN_ESTIMATE = 3000  # a 1200 px photo is about 1,500 tokens; the form adds the rest
MAX_OUTPUT_TOKENS = 500

TOOL = {
    "name": "tag_piece",
    "description": "Fill in the Wardrobe form for the piece of clothing in the photo.",
    "input_schema": {
        "type": "object",
        "properties": {
            "name": {"type": "string", "description": "Short plain name, e.g. 'Navy wool jumper'. At most 40 characters."},
            "layer": {"type": "string", "enum": list(wardrobe.LAYERS)},
            "category": {"type": "string", "description": "One key from the kinds for that layer."},
            "colours": {"type": "array", "items": {"type": "string", "enum": list(wardrobe.COLOURS)}, "maxItems": 3},
            "warmth": {"type": "integer", "minimum": 1, "maximum": 5},
            "formality": {"type": "integer", "minimum": 1, "maximum": 5},
            "comfort": {"type": "integer", "minimum": 1, "maximum": 5},
            "rain_ok": {"type": "boolean"},
            "seasons": {"type": "array", "items": {"type": "string", "enum": list(wardrobe.SEASONS)}},
            "look": {
                "type": "object",
                "description": "How to draw it on a simple figure.",
                "properties": {
                    **{key: {"type": "string", "enum": list(options)} for key, options in wardrobe.LOOK_OPTIONS.items()},
                    "shade": {"type": "string", "description": "The main colour as a hex code, e.g. #2A3858."},
                },
            },
        },
        "required": ["name", "layer", "category", "colours", "warmth", "formality"],
    },
}


def _prompt() -> str:
    kinds = "; ".join(f"{layer}: {', '.join(kinds)}" for layer, kinds in wardrobe.CATEGORIES.items())
    return (
        "You are the Stylist on Marcus's ship, tagging one piece of his clothing from a photo for his closet in "
        "Melbourne, Australia. Fill in the tag_piece form for the main piece in the photo. Use only the listed keys.\n"
        f"Layers: {', '.join(wardrobe.LAYERS)}.\nKinds per layer: {kinds}.\n"
        "Warmth 1 = singlet-light, 3 = a light jumper, 5 = a heavy winter coat. "
        "Formality 1 = lounge or gym, 2 = casual, 3 = smart casual, 4 = smart, 5 = formal. "
        "Comfort 1 = stiff, 5 = very comfy. rain_ok only for things that keep rain off or don't mind getting wet. "
        "Seasons: leave empty if it suits any time of year. Colours: the main one to three, or 'pattern' for a busy print. "
        "Look: sleeves, neckline, fit, length (short = shorts or cropped, long = long coat), pattern, and the main "
        "colour as a hex shade, so the piece can be drawn on a simple figure. "
        "If you can't see a piece of clothing, still answer with your best guess and an empty name."
    )


# ---------------------------------------------------------------- which pieces

def queue(session: Session) -> list[WardrobeItem]:
    rows = session.exec(select(WardrobeItem).where(WardrobeItem.tag_state == "needs_tags",
                                                   WardrobeItem.status != "removed",
                                                   WardrobeItem.photo != "",
                                                   WardrobeItem.ai_attempts < MAX_ATTEMPTS)
                        .order_by(WardrobeItem.created_at, WardrobeItem.id)).all()
    return [row for row in rows if not wardrobe.is_tagged(row)]


def enabled() -> bool:
    """Tagging may run here. The preview server never calls a model."""
    return not preview_mode() and os.getenv("WARDROBE_AI_TAGGING", "true").strip().lower() == "true"


_home_can_see: bool = False  # learned from the home model the last time it was asked


def available() -> bool:
    """Whether a model that can read photos is there, so the room can say the Stylist is on it."""
    return enabled() and (bool(os.getenv("ANTHROPIC_API_KEY")) or _home_can_see)


# ---------------------------------------------------------------- applying a suggestion

def _scale(value) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if 1 <= number <= 5 else None


def apply_suggestion(session: Session, item: WardrobeItem, raw: dict, source: str) -> bool:
    """Fill the empty fields from a model's answer, keeping only known words. True if anything was filled."""
    filled = False
    name = re.sub(r"\s+", " ", str(raw.get("name") or "")).strip()[:40]
    if not item.name and name:
        item.name, filled = name[0].upper() + name[1:], True
    if not item.layer and raw.get("layer") in wardrobe.LAYERS:
        item.layer, filled = raw["layer"], True
    if not item.category and item.layer and raw.get("category") in wardrobe.CATEGORIES[item.layer]:
        item.category, filled = raw["category"], True
    colours = [c for c in dict.fromkeys(raw.get("colours") or []) if c in wardrobe.COLOURS][:6]
    if not wardrobe._list(item.colours) and colours:
        item.colours, filled = json.dumps(colours), True
    for key in wardrobe.SCALES:
        value = _scale(raw.get(key))
        if getattr(item, key) is None and value is not None:
            setattr(item, key, value)
            filled = True
    if raw.get("rain_ok") is True and not item.rain_ok:
        item.rain_ok, filled = True, True
    seasons = [s for s in dict.fromkeys(raw.get("seasons") or []) if s in wardrobe.SEASONS]
    if not wardrobe._list(item.seasons) and seasons and len(seasons) < len(wardrobe.SEASONS):
        item.seasons, filled = json.dumps(seasons), True
    if filled and not wardrobe.own_look(item):
        # The look only rides along with real tags; on its own it isn't worth a suggestion.
        item.look = json.dumps(wardrobe.clean_look(raw.get("look"), item.layer, item.category))
    if filled:
        item.tag_state, item.ai_source = "suggested", source
    item.updated_at = datetime.now(timezone.utc)
    session.add(item)
    session.commit()
    return filled


def _parse(text: str) -> dict | None:
    match = re.search(r"\{.*\}", text or "", re.S)
    if not match:
        return None
    try:
        value = json.loads(match.group(0))
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


# ---------------------------------------------------------------- the models

def _timeout() -> httpx.Timeout:
    return httpx.Timeout(float(os.getenv("MODEL_TIMEOUT_SECONDS", "90")),
                         connect=float(os.getenv("MODEL_CONNECT_TIMEOUT_SECONDS", "4")))


async def _home_vision_model() -> tuple[str, str] | None:
    """The home model, if it says it can read photos."""
    global _home_can_see
    base = os.getenv("OLLAMA_PRIMARY_URL", "http://127.0.0.1:11434").rstrip("/")
    model = os.getenv("OLLAMA_VISION_MODEL") or os.getenv("OLLAMA_PRIMARY_MODEL", "qwen3.5:9b")
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(5.0)) as client:
            response = await client.post(f"{base}/api/show", json={"model": model})
            response.raise_for_status()
        _home_can_see = "vision" in (response.json().get("capabilities") or [])
    except Exception:
        _home_can_see = False
    return (base, model) if _home_can_see else None


async def ask_home(photo: bytes) -> tuple[dict | None, str]:
    found = await _home_vision_model()
    if found is None:
        return None, ""
    base, model = found
    payload = {"model": model, "stream": False, "think": False, "format": TOOL["input_schema"],
               "messages": [{"role": "user", "content": _prompt() + "\nAnswer with the form as JSON only.",
                             "images": [base64.b64encode(photo).decode()]}]}
    try:
        async with httpx.AsyncClient(timeout=_timeout()) as client:
            response = await client.post(f"{base}/api/chat", json=payload)
            response.raise_for_status()
        return _parse((response.json().get("message") or {}).get("content", "")), f"ollama:{model}"
    except Exception as exc:
        log.info("Home model couldn't tag a photo (%s)", type(exc).__name__)
        return None, ""


def _claude_budget(session: Session) -> str | None:
    """Why tagging can't use Claude right now, or None. Crew chat keeps the last calls of each day."""
    if preview_mode() or not os.getenv("ANTHROPIC_API_KEY"):
        return "Claude isn't set up"
    status = deep_reasoning.usage_status(session)
    if status["today_calls"] >= status["today_limit"] - CHAT_HEADROOM:
        return "today's Claude calls are kept for crew chat"
    day_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    used = sum(1 for row in session.exec(select(ClaudeUsage).where(ClaudeUsage.reason == REASON)).all()
               if deep_reasoning._aware(row.created_at) >= day_start and row.status != "failed")
    if used >= deep_reasoning._setting_int("WARDROBE_TAGGING_DAILY_MAX", 20):
        return "today's tagging share is used"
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
        "messages": [{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": base64.b64encode(photo).decode()}},
            {"type": "text", "text": "Tag this piece by calling tag_piece."},
        ]}],
    }
    try:
        async with httpx.AsyncClient(timeout=_timeout()) as client:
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
        log.warning("Claude couldn't tag a photo (%s)", type(exc).__name__)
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
        answer = _parse("\n".join(block.get("text", "") for block in blocks if block.get("type") == "text"))
    return answer, "claude", None


# ---------------------------------------------------------------- running it

async def tag_one(session: Session, item: WardrobeItem) -> str:
    """Try to tag one piece. Returns "suggested", "nothing", "skipped" (caps; try later) or "gone"."""
    path = wardrobe.photo_path(item.photo)
    if path is None:
        item.ai_attempts = MAX_ATTEMPTS  # the file is missing; don't keep trying
        session.add(item)
        session.commit()
        return "gone"
    photo = path.read_bytes()
    media_type = "image/png" if path.suffix == ".png" else "image/jpeg"
    answer, source = await ask_home(photo)
    if answer is None:
        room = session.get(Room, wardrobe.ROOM)
        member = crew_seats.member_for(session, room) if room else None
        answer, source, skipped = await ask_claude(session, photo, media_type, member.name if member else "Stylist")
        if answer is None and skipped:
            return "skipped"
    session.refresh(item)  # Marcus may have changed it while the model was thinking
    item.ai_attempts += 1
    item.ai_tried_at = datetime.now(timezone.utc)
    if item.tag_state != "needs_tags" or answer is None:
        session.add(item)
        session.commit()
        return "nothing"
    return "suggested" if apply_suggestion(session, item, answer, source) else "nothing"


async def tag_pending(limit: int = 5) -> int:
    """Tag up to `limit` waiting pieces. Stops early when the caps say so. Returns how many were suggested."""
    if not enabled() or _running.locked():
        return 0
    done = 0
    async with _running:  # the scheduler and a just-added photo never tag the same piece twice
        with Session(engine) as session:
            for item in queue(session)[:limit]:
                result = await tag_one(session, item)
                if result == "skipped":
                    break
                done += result == "suggested"
    return done


async def tagging_job() -> None:
    try:
        count = await tag_pending()
        if count:
            log.info("The Stylist suggested tags for %s piece%s", count, "" if count == 1 else "s")
    except Exception as exc:
        log.warning("Wardrobe tagging failed (%s)", type(exc).__name__)
