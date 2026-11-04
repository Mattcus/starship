"""Which model answers crew conversations: Claude within the spending limits, or local Ollama.

Background work (check-ins, opportunity scans, briefings, meetings) always stays
local. Only live chat turns come here. If Claude is switched off, over a limit
or unavailable, the turn is answered locally and the label says why.
"""
from __future__ import annotations

import json
import logging
import os

import httpx
from sqlmodel import Session

from . import ai, deep_reasoning
from .runtime import preview_mode

log = logging.getLogger(__name__)

CHOICES = {"claude", "local"}


def selected(session: Session) -> str:
    from .notifications import settings_for
    choice = (settings_for(session).chat_model or "claude").strip().lower()
    return choice if choice in CHOICES else "claude"


def claude_available() -> bool:
    return bool(os.getenv("ANTHROPIC_API_KEY")) and not preview_mode()


def claude_selected(session: Session) -> bool:
    return selected(session) == "claude" and claude_available()


def _estimate_input_tokens(messages: list[dict], tool_schemas: list[dict]) -> int:
    # About 3.5 characters per token for English prose and JSON; padded for safety.
    chars = sum(len(str(message.get("content") or "")) for message in messages) + len(json.dumps(tool_schemas))
    return int(chars / 3.5 * 1.15) + 200


def local_label(completion: ai.Completion, reason: str) -> ai.Completion:
    completion.model = f"{completion.model} · {reason}" if reason else completion.model
    return completion


async def complete(session: Session, member, messages: list[dict], tool_schemas: list[dict] | None = None,
                   force_tool: str | None = None, max_output: int | None = None) -> ai.Completion:
    """Answer one crew chat model call with the selected model, keeping Claude inside its budget."""
    tool_schemas = ai.TOOLS if tool_schemas is None else tool_schemas
    if not claude_selected(session):
        return await ai.complete(member, messages, tool_schemas=tool_schemas, force_tool=force_tool)

    model = deep_reasoning.MODEL_DEFAULT
    max_output = max_output or deep_reasoning._setting_int("ANTHROPIC_MAX_OUTPUT_TOKENS", 2000, 256)
    max_input = deep_reasoning._setting_int("ANTHROPIC_MAX_INPUT_TOKENS", 24000, 1000)
    estimate = _estimate_input_tokens(messages, tool_schemas)
    if estimate > max_input:
        return local_label(await ai.complete(member, messages, tool_schemas=tool_schemas, force_tool=force_tool),
                           "too long for Claude")
    reserve = 1.05 * (estimate * deep_reasoning.INPUT_USD_PER_MILLION + max_output * deep_reasoning.OUTPUT_USD_PER_MILLION) / 1_000_000
    reservation, limit_reason = deep_reasoning._reserve(session, member_name=member.name, reason="crew chat",
                                                        model=model, reserve_usd=reserve)
    if reservation is None:
        log.info("Claude chat skipped: %s", limit_reason)
        return local_label(await ai.complete(member, messages, tool_schemas=tool_schemas, force_tool=force_tool),
                           "Claude limit reached")
    timeout = httpx.Timeout(float(os.getenv("MODEL_TIMEOUT_SECONDS", "90")),
                            connect=float(os.getenv("MODEL_CONNECT_TIMEOUT_SECONDS", "4")))
    try:
        completion = await ai.claude_chat(model, messages, tool_schemas, timeout, max_output, force_tool)
    except Exception as exc:
        # An HTTP error status was not billed; anything else might have been, so keep the reservation.
        billed = not isinstance(exc, httpx.HTTPStatusError)
        reservation.status = "uncertain" if billed else "failed"
        if not billed:
            reservation.reserved_usd = 0.0
        session.add(reservation)
        session.commit()
        log.warning("Claude chat failed (%s); answering locally", type(exc).__name__)
        return local_label(await ai.complete(member, messages, tool_schemas=tool_schemas, force_tool=force_tool),
                           "Claude unavailable")
    reservation.input_tokens = completion.input_tokens
    reservation.output_tokens = completion.output_tokens
    reservation.cost_usd = (completion.input_tokens * deep_reasoning.INPUT_USD_PER_MILLION
                            + completion.output_tokens * deep_reasoning.OUTPUT_USD_PER_MILLION) / 1_000_000
    reservation.reserved_usd = 0.0
    reservation.status = "succeeded"
    session.add(reservation)
    session.commit()
    return completion
