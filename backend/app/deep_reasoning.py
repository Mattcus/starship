"""Automatic, strictly budgeted Claude deep reviews layered over local replies."""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone

import httpx
from sqlmodel import Session, select

from . import ai
from .runtime import preview_mode
from .models import ClaudeUsage


MODEL_DEFAULT = "claude-sonnet-5-5"
INPUT_USD_PER_MILLION = 2.0
OUTPUT_USD_PER_MILLION = 10.0


def _setting_int(name: str, default: int, minimum: int = 0) -> int:
    try:
        return max(minimum, int(os.getenv(name, str(default))))
    except (TypeError, ValueError):
        return default


def _setting_float(name: str, default: float) -> float:
    try:
        return max(0.0, float(os.getenv(name, str(default))))
    except (TypeError, ValueError):
        return default


def enabled() -> bool:
    if preview_mode():
        return False
    return os.getenv("ANTHROPIC_DEEP_REVIEW_ENABLED", "true").lower() == "true" and bool(os.getenv("ANTHROPIC_API_KEY"))


def _periods(now: datetime | None = None) -> tuple[datetime, datetime, datetime]:
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    start_day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    start_month = start_day.replace(day=1)
    return now, start_day, start_month


def _aware(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _chat_choice(session: Session) -> str:
    from . import chat_model
    return chat_model.selected(session)


def usage_status(session: Session) -> dict:
    """Return non-secret usage and hard-limit state for the settings view."""
    now, day_start, month_start = _periods()
    # A request Anthropic rejected with an error status was not billed.
    rows = [row for row in session.exec(select(ClaudeUsage)).all() if row.status != "failed"]
    daily = [row for row in rows if _aware(row.created_at) >= day_start]
    monthly = [row for row in rows if _aware(row.created_at) >= month_start]
    return {
        "configured": enabled(),
        "enabled": os.getenv("ANTHROPIC_DEEP_REVIEW_ENABLED", "true").lower() == "true",
        "model": MODEL_DEFAULT,
        "chat_model": _chat_choice(session),
        "today_calls": len(daily),
        "today_limit": _setting_int("ANTHROPIC_DAILY_CALL_LIMIT", 60),
        "month_calls": len(monthly),
        "month_call_limit": _setting_int("ANTHROPIC_MONTHLY_CALL_LIMIT", 900),
        "month_spend_usd": round(sum(row.cost_usd for row in monthly), 4),
        "month_reserved_usd": round(sum(row.reserved_usd for row in monthly), 4),
        "month_spend_limit_usd": _setting_float("ANTHROPIC_MONTHLY_SPEND_LIMIT_USD", 15.0),
        "max_input_tokens": _setting_int("ANTHROPIC_MAX_INPUT_TOKENS", 24000, 1000),
        "max_output_tokens": _setting_int("ANTHROPIC_MAX_OUTPUT_TOKENS", 2000, 256),
        "resets_at": (month_start.replace(year=month_start.year + (1 if month_start.month == 12 else 0),
                                            month=1 if month_start.month == 12 else month_start.month + 1)).isoformat(),
    }


def _mandatory_reason(content: str) -> str | None:
    text = content.casefold()
    if re.search(r"\b(?:create|start|set\s+up)\b.{0,80}\bproject\b", text) and re.search(r"\b(?:task|tasks|milestone|finish line|deliverable|scope|outcome)\b", text):
        return "scoping a new project and its initial work"
    if re.search(r"\b(opportunit(?:y|ies)|grant|competition|funding|job|contract)\b", text) and re.search(
        r"\b(suitab(?:le|ility)|fit|match(?:es|ing)?|worth (?:pursuing|applying)|should i apply|compare|weigh)\b", text
    ):
        return "opportunity fit against your circumstances"
    if re.search(r"\b(untangle|conflicting priorities|conflicting requirements|trade[- ]?off|competing constraints|resolve the conflict|conflicts?)\b", text):
        return "untangling conflicting requirements or priorities"
    if re.search(r"\b(project review|review (?:my |the |this )?project|review.{0,80}\bprojects?\b|project scope|scop(?:e|ing) (?:this |the |a |new )?project|scope (?:this |the |a |new )?project|feasibility review|project risks|milestone review)\b", text):
        return "substantial project review or scoping"
    return None


_COMPLEXITY_TERMS = re.compile(
    r"\b(compare|weigh|evaluate|trade[- ]?off|strategy|strategic|several|multiple|long[- ]term|"
    r"uncertain|uncertainty|complex|consequences|consequential|prioriti[sz]e|balance|decision|recommendation)\b",
    re.IGNORECASE,
)


async def _local_reasoning_decision(member, request: str, local_answer: str) -> tuple[bool, str]:
    """Let the local primary decide only for messages that passed a complexity gate."""
    words = re.findall(r"\b\w+\b", request)
    markers = _COMPLEXITY_TERMS.findall(request)
    if len(request) < 220 and len(words) < 35 and len(markers) == 0:
        return False, ""
    router_messages = [
        {"role": "system", "content": (
            "You are STARSHIP's private model-cost router. Decide whether this request needs a separate Claude Sonnet deep review. "
            "Say YES when Claude's stronger reasoning would materially improve the usefulness, personalization, or reliability of the answer, especially when there are several factors, uncertainty, a meaningful career or income decision, or a risk of overlooking context. "
            "Keep greetings, simple factual lookups, routine project edits, and straightforward summaries local. The local answer is already usable; request Claude only when its added value is real. "
            "Reply in exactly one line: NO, or YES | short reason. Never answer the user's request."
        )},
        {"role": "user", "content": f"Crew role: {member.role}. Request: {request[:5000]}\nLocal draft: {local_answer[:1500]}"},
    ]
    try:
        routed = await ai.complete(member, router_messages, tool_schemas=[])
    except Exception:
        return False, ""
    routed_text = (routed.text or "").strip()
    if not routed_text:
        return False, ""
    line = routed_text.splitlines()[0].strip()
    if re.match(r"^YES\b", line, re.IGNORECASE):
        reason = re.sub(r"^YES\s*(?:\|\s*)?", "", line, flags=re.IGNORECASE).strip()
        return True, reason[:160] or "unusually complex request"
    return False, ""


def _sanitize(text: str) -> str:
    text = re.sub(r"(?i)(?:sk-ant-|sk-proj-|ghp_|github_pat_|xox[baprs]-)[a-z0-9_-]{12,}", "[redacted credential]", text)
    text = re.sub(r"(?i)bearer\s+[a-z0-9._~+/-]{12,}", "Bearer [redacted credential]", text)
    text = re.sub(r"(?i)(api[_ -]?key|password|secret)\s*[:=]\s*[^\s,;]+", r"\1=[redacted]", text)
    return text


def _review_messages(conversation: list[dict], request: str, local_answer: str, member) -> tuple[str, list[dict]]:
    system = (
        f"You are providing a private reasoning pass for STARSHIP crew member {member.name}, whose role is: {member.role}. "
        f"Their working style is: {member.personality or 'Warm, concise, thoughtful, and practical.'} "
        "The crew member, not you, owns the conversation and will present the result in their own voice. "
        "Analyze the request carefully, surface assumptions and material tradeoffs, correct gaps in the local draft, "
        "and return a concise improved response. Use only the supplied facts; mark uncertainty. Do not invoke tools, "
        "claim to have changed records, or create approval state. Any project/task/calendar change still requires STARSHIP's approval card."
    )
    recent = [
        {"role": item.get("role"), "content": _sanitize(str(item.get("content", "")))}
        for item in conversation if item.get("role") in {"user", "assistant"} and item.get("content")
    ][-6:]
    while recent and recent[0]["role"] != "user":
        recent.pop(0)
    current = _sanitize(request)
    # Current message is already the final user item in the conversation. Keep
    # its exact wording and put the local draft last as material for review.
    if not recent or recent[-1]["role"] != "user" or recent[-1]["content"] != current:
        recent.append({"role": "user", "content": current})
    recent.append({"role": "assistant", "content": "Local crew draft for review:\n" + _sanitize(local_answer[:8000])})
    return system, recent


def _reserve(session: Session, *, member_name: str, reason: str, model: str, reserve_usd: float) -> tuple[ClaudeUsage | None, str | None]:
    """Atomically reserve the worst-case request cost before sending it."""
    session.commit()
    connection = session.connection()
    if connection.dialect.name == "sqlite":
        connection.exec_driver_sql("BEGIN IMMEDIATE")
    status = usage_status(session)
    _, _, month_start = _periods()
    rows = list(session.exec(select(ClaudeUsage)).all())
    monthly = [row for row in rows if _aware(row.created_at) >= month_start]
    exact_spend = sum(row.cost_usd for row in monthly)
    exact_reservations = sum(row.reserved_usd for row in monthly)
    if status["today_calls"] >= status["today_limit"]:
        session.rollback()
        return None, "today's Claude call limit has been reached"
    if status["month_calls"] >= status["month_call_limit"]:
        session.rollback()
        return None, "this month's Claude call limit has been reached"
    if exact_spend + exact_reservations + reserve_usd > status["month_spend_limit_usd"] + 1e-9:
        session.rollback()
        return None, "this month's Claude spending limit has been reached"
    record = ClaudeUsage(member_name=member_name, reason=reason, model_name=model, reserved_usd=reserve_usd)
    session.add(record)
    session.commit()
    session.refresh(record)
    return record, None


async def maybe_supercharge(session: Session, member, request: str, local_answer: str, conversation: list[dict], *, allow: bool = True) -> tuple[str, str | None, str | None]:
    """Return a richer answer when a budgeted Claude pass is warranted.

    Result is (answer, provider/model label, status note). A failure or limit
    never routes the normal conversation away from local Ollama.
    """
    if not allow or not enabled() or not local_answer.strip():
        return local_answer, None, None
    from . import chat_model
    if chat_model.claude_selected(session):
        # Claude already answers crew chats; a second Claude pass would only double the cost.
        return local_answer, None, None
    reason = _mandatory_reason(request)
    if reason is None:
        should_call, reason = await _local_reasoning_decision(member, request, local_answer)
        if not should_call:
            return local_answer, None, None
    # Keep this pinned to the rate-card entry used for hard spend reservations.
    model = MODEL_DEFAULT
    max_input = _setting_int("ANTHROPIC_MAX_INPUT_TOKENS", 24000, 1000)
    max_output = _setting_int("ANTHROPIC_MAX_OUTPUT_TOKENS", 2000, 256)
    timeout = httpx.Timeout(float(os.getenv("MODEL_TIMEOUT_SECONDS", "90")), connect=float(os.getenv("MODEL_CONNECT_TIMEOUT_SECONDS", "4")))
    system, messages = _review_messages(conversation, request, local_answer, member)
    try:
        input_tokens = await ai._count_anthropic_input_tokens(model, system, messages, timeout)
        if input_tokens > max_input:
            # Discard older context first; never truncate the current request.
            while input_tokens > max_input and len(messages) > 2:
                if len(messages) > 3 and messages[0].get("role") == "user" and messages[1].get("role") == "assistant":
                    del messages[:2]
                else:
                    messages.pop(0)
                while len(messages) > 2 and messages[0].get("role") != "user":
                    messages.pop(0)
                input_tokens = await ai._count_anthropic_input_tokens(model, system, messages, timeout)
            if input_tokens > max_input:
                return local_answer, None, "Claude review skipped because the request exceeded its input limit; handled locally."
    except Exception:
        return local_answer, None, "Claude review was unavailable; handled locally."

    reserve = 1.05 * (input_tokens * INPUT_USD_PER_MILLION + max_output * OUTPUT_USD_PER_MILLION) / 1_000_000
    reservation, limit_reason = _reserve(session, member_name=member.name, reason=reason, model=model, reserve_usd=reserve)
    if reservation is None:
        return local_answer, None, f"Claude review skipped because {limit_reason}; handled locally."
    try:
        reviewed, actual_input, actual_output = await ai.claude_deep_review(model, system, messages, timeout, max_output)
        actual_cost = (actual_input * INPUT_USD_PER_MILLION + actual_output * OUTPUT_USD_PER_MILLION) / 1_000_000
        reservation.input_tokens = actual_input
        reservation.output_tokens = actual_output
        reservation.cost_usd = actual_cost
        reservation.reserved_usd = 0.0
        reservation.status = "succeeded" if reviewed else "empty"
        session.add(reservation)
        session.commit()
        if not reviewed:
            return local_answer, None, "Claude returned an empty review; the local answer is shown."
        return reviewed, model, f"Deep review by Claude: {reason}."
    except httpx.HTTPStatusError:
        # Anthropic answered with an error status, so nothing was billed:
        # release the reservation instead of holding it for the whole month.
        reservation.status = "failed"
        reservation.reserved_usd = 0.0
        session.add(reservation)
        session.commit()
        return local_answer, None, "Claude review did not complete; the local answer is shown."
    except Exception:
        # Keep the full reservation on an indeterminate provider failure. This
        # is conservative if a request completed upstream but its response was lost.
        reservation.status = "uncertain"
        session.add(reservation)
        session.commit()
        return local_answer, None, "Claude review did not complete; the local answer is shown. Reserved usage is held conservatively."
