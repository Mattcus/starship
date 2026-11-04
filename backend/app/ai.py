"""Local-first chat routing, with an explicit bounded Claude reasoning pass."""
import json
import logging
import os
import re
import ast
from dataclasses import dataclass
from typing import Any

import httpx

log = logging.getLogger(__name__)


TOOLS = [
    {"type": "function", "function": {
        "name": "list_projects",
        "description": "List current projects and their status, progress, priority, and deadline.",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
    }},
    {"type": "function", "function": {
        "name": "record_received_income",
        "description": "Propose logging money that has already arrived in Marcus's account. Link every receipt to an existing project. Use one record per deposit, milestone payment, royalty payout, or product-sales payout; never combine separate receipts. Ask if the project or amount is unclear. The user must approve the dated receipt before it is saved.",
        "parameters": {"type": "object", "properties": {
            "project_id": {"type": "integer"}, "amount": {"type": "number", "exclusiveMinimum": 0},
            "received_on": {"type": "string", "description": "Date the money arrived, YYYY-MM-DD; use today's local date only if the user says it arrived today."},
            "receipt_type": {"type": "string", "enum": ["payment", "deposit", "milestone", "royalty", "product_sale", "other"]},
            "note": {"type": "string"}
        }, "required": ["project_id", "amount", "received_on", "receipt_type"], "additionalProperties": False}
    }},
    {"type": "function", "function": {
        "name": "create_project",
        "description": "Propose a new project after asking brief follow-up questions for missing essentials. If the user supplies tasks for this new project, include them in initial_tasks so they appear in the same approval card and are created with the project. Preserve task titles and details without invention. Never invent the finish line or deadline; set deadline_status to no_deadline only when the user confirms it, and set scope_status to open_ended only when confirmed. The user must approve before it is saved.",
        "parameters": {"type": "object", "properties": {
            "title": {"type": "string"}, "description": {"type": "string"},
            "type": {"type": "string", "enum": ["finite", "ongoing"]}, "work_type": {"type": "string", "enum": ["commission", "personal", "other", "unspecified"]},
            "category": {"type": "string"}, "status": {"type": "string", "enum": ["idea", "active", "blocked", "paused", "done"]},
            "progress": {"type": "integer", "minimum": 0, "maximum": 100}, "deadline": {"type": ["string", "null"], "description": "YYYY-MM-DD or null"},
            "deadline_status": {"type": "string", "enum": ["unknown", "has_deadline", "no_deadline"], "description": "Use no_deadline only when Marcus explicitly confirms there is no deadline."},
            "scope_status": {"type": "string", "enum": ["unknown", "defined", "open_ended"], "description": "Use open_ended only when Marcus explicitly confirms the work has no finite finish line."},
            "cadence": {"type": "string"}, "priority": {"type": "string", "enum": ["low", "medium", "high", "main"]}, "tags": {"type": "string"}, "notes": {"type": "string"},
            "initial_tasks": {"type": "array", "description": "Tasks explicitly provided for this newly created project. Do not invent tasks. Preserve each source heading as section.", "items": {"type": "object", "properties": {"title": {"type": "string"}, "section": {"type": "string"}, "description": {"type": "string"}, "estimate_minutes": {"type": ["integer", "null"]}, "due_date": {"type": ["string", "null"], "description": "YYYY-MM-DD or null"}}, "required": ["title"], "additionalProperties": False}}
        }, "required": ["title"], "additionalProperties": False},
    }},
    {"type": "function", "function": {
        "name": "update_project",
        "description": "Propose an update to an existing project. The user must approve it before it is saved.",
        "parameters": {"type": "object", "properties": {
            "project_id": {"type": "integer"}, "changes": {"type": "object", "description": "Project fields to change. Record deadline_status as no_deadline and scope_status as open_ended only when Marcus has explicitly confirmed them.", "properties": {
                "title": {"type": "string"}, "description": {"type": "string"},
                "type": {"type": "string", "enum": ["finite", "ongoing"]}, "work_type": {"type": "string", "enum": ["commission", "personal", "other", "unspecified"]}, "category": {"type": "string"},
                "status": {"type": "string", "enum": ["idea", "active", "blocked", "paused", "done"]},
                "progress": {"type": "integer", "minimum": 0, "maximum": 100},
                "deadline": {"type": ["string", "null"], "description": "YYYY-MM-DD or null"},
                "deadline_status": {"type": "string", "enum": ["unknown", "has_deadline", "no_deadline"]},
                "scope_status": {"type": "string", "enum": ["unknown", "defined", "open_ended"]},
                "cadence": {"type": "string"}, "priority": {"type": "string", "enum": ["low", "medium", "high", "main"]},
                "tags": {"type": "string"}, "notes": {"type": "string"}
            }, "additionalProperties": False}
        }, "required": ["project_id", "changes"], "additionalProperties": False},
    }},
    {"type": "function", "function": {
        "name": "update_projects",
        "description": "Propose coordinated updates to multiple existing Starship projects in one approval card. Include one update per mentioned project, using only facts the user stated. The user must approve before any project is saved.",
        "parameters": {"type": "object", "properties": {
            "updates": {"type": "array", "items": {"type": "object", "properties": {
                "project_id": {"type": "integer"},
                "changes": {"type": "object", "description": "Project fields to change", "additionalProperties": True}
            }, "required": ["project_id", "changes"], "additionalProperties": False}}
        }, "required": ["updates"], "additionalProperties": False},
    }},
    {"type": "function", "function": {
        "name": "create_crew_member",
        "description": "Propose a new AI crew member. The user must approve the profile before it is saved.",
        "parameters": {"type": "object", "properties": {
            "name": {"type": "string"}, "role": {"type": "string"},
            "description": {"type": "string"}, "personality": {"type": "string"},
            "avatar": {"type": "string"}
        }, "required": ["name", "role", "description", "personality"], "additionalProperties": False},
    }},
    {"type": "function", "function": {
        "name": "update_crew_member",
        "description": "Propose edits to an existing crew member's profile. The user must approve the edits before they are saved.",
        "parameters": {"type": "object", "properties": {
            "member_id": {"type": "integer"}, "changes": {"type": "object", "properties": {
                "name": {"type": "string"}, "role": {"type": "string"},
                "description": {"type": "string"}, "personality": {"type": "string"},
                "avatar": {"type": "string"}, "active": {"type": "boolean"},
                "check_in_style": {"type": "string"}, "check_in_frequency": {"type": "string"},
                "quiet_hours": {"type": "string"}
            }, "additionalProperties": False}
        }, "required": ["member_id", "changes"], "additionalProperties": False},
    }},
    {"type": "function", "function": {
        "name": "list_project_tasks",
        "description": "Read the current tasks for a project.",
        "parameters": {"type": "object", "properties": {"project_id": {"type": "integer"}}, "required": ["project_id"], "additionalProperties": False},
    }},
    {"type": "function", "function": {
        "name": "create_project_task",
        "description": "Propose a task under an existing project. The user must approve it before it is saved.",
        "parameters": {"type": "object", "properties": {
            "project_id": {"type": "integer"}, "title": {"type": "string"},
            "section": {"type": "string", "description": "Optional task group heading within the project"},
            "description": {"type": "string"}, "estimate_minutes": {"type": ["integer", "null"]},
            "due_date": {"type": ["string", "null"], "description": "YYYY-MM-DD or null"}
        }, "required": ["project_id", "title"], "additionalProperties": False},
    }},
    {"type": "function", "function": {
        "name": "update_project_task",
        "description": "Propose a task title, details, due date, estimate, or status change. The user must approve it.",
        "parameters": {"type": "object", "properties": {
            "task_id": {"type": "integer"}, "changes": {"type": "object", "properties": {
                "title": {"type": "string"}, "section": {"type": "string"}, "description": {"type": "string"},
                "status": {"type": "string", "enum": ["todo", "in_progress", "blocked", "done"]},
                "estimate_minutes": {"type": ["integer", "null"]}, "due_date": {"type": ["string", "null"]}
            }, "additionalProperties": False}
        }, "required": ["task_id", "changes"], "additionalProperties": False},
    }},
    {"type": "function", "function": {
        "name": "propose_calendar_block",
        "description": "Suggest a work block for a project or task. This creates a pending proposal; it does not write to the calendar until the user approves it.",
        "parameters": {"type": "object", "properties": {
            "title": {"type": "string"}, "start_at": {"type": "string", "description": "ISO 8601 datetime with timezone"},
            "end_at": {"type": "string", "description": "ISO 8601 datetime with timezone"},
            "reason": {"type": "string"}, "project_id": {"type": ["integer", "null"]}, "task_id": {"type": ["integer", "null"]}
        }, "required": ["title", "start_at", "end_at", "reason"], "additionalProperties": False},
    }},
    {"type": "function", "function": {
        "name": "list_opportunities",
        "description": "Read current open opportunities and contacts saved in Starship, including pipeline stage, fit, deadlines, and follow-up context.",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
    }},
    {"type": "function", "function": {
        "name": "list_calendar_events",
        "description": "Read calendar events currently cached in Starship for an inclusive local date range. Each result includes the local date, weekday, start/end timestamps with timezone offsets, and UTC audit values. Use the supplied local weekday and time exactly; never infer weekdays or read UTC timestamps as local time. This reads only events from the last successful calendar sync; it does not prove the calendar is clear if the sync is stale.",
        "parameters": {"type": "object", "properties": {
            "start_date": {"type": "string", "description": "Inclusive start date, YYYY-MM-DD"},
            "end_date": {"type": "string", "description": "Inclusive end date, YYYY-MM-DD"}
        }, "required": ["start_date", "end_date"], "additionalProperties": False},
    }},
]
# Both chat surfaces use the same tool set; the private chat is scoped by its
# crew member's identity and remit, not by a weaker set of capabilities.
from .crew_actions import HANDOFF_TOOL, TOOLS as _CREW_TOOLS  # noqa: E402

TOOLS = TOOLS + _CREW_TOOLS
PROJECT_TOOLS = TOOLS
# Private chats can also hand a conversation over to Main Chat.
PRIVATE_TOOLS = TOOLS + [HANDOFF_TOOL]


def requested_action_tool(content: str, *, project_names: list[str] | None = None, task_names: list[str] | None = None) -> str | None:
    """Narrowly identify explicit write requests so smaller local models call the right tool."""
    from .day_plan import looks_like_day_plan
    if looks_like_day_plan(content):
        return "plan_day"
    text = content.casefold()
    if re.search(r"\b(received|got paid|payment came|money came|royalt(?:y|ies)|product sales|sales payout)\b", text) and re.search(r"\$\s?\d|\b\d+(?:\.\d{1,2})?\s?(?:aud|dollars?)\b", text):
        return "record_received_income"
    # "Give me an update on X" is a status question, not a request to edit X.
    text = re.sub(r"\b(?:give|provide|send)\s+(?:me\s+)?(?:an?\s+)?update\s+on\b|\bupdate\s+me\s+on\b", "status of", text)
    verb = r"\b(?:add|create|make|break\s+down|split|track|update|edit|change|set|mark|complete|finish|rename|schedule|book|propose)\b"
    if not re.search(verb, text):
        return None
    def matches_record(names: list[str] | None) -> bool:
        words = set(re.findall(r"[a-z0-9]+", text))
        for name in names or []:
            title_words = set(re.findall(r"[a-z0-9]+", name.casefold()))
            title_words = {word for word in title_words if len(word) > 2}
            if title_words and (name.casefold() in text or len(title_words & words) / len(title_words) >= 0.6):
                return True
        return False

    matches_task = matches_record(task_names)
    matches_project = matches_record(project_names)
    matched_project_names = [name for name in project_names or [] if name.casefold() in text]
    batch_change = re.search(r"\b(?:updat(?:e|ed|ing)|edit|change|set|mark|clos(?:e|ed|ing)|complete|finish|bring)\b|up\s+to\s+date", text)
    if len(matched_project_names) > 1 and batch_change:
        return "update_projects"
    names_project = re.search(r"\bproject\b", text) is not None
    has_project = names_project or matches_project
    create_verb = re.search(r"\b(?:create|make|start|set\s+up|add)\b", text)
    # New-project requests can include a task list. Route those to project
    # creation first; task creation is only valid against an existing record.
    explicit_new_project = re.search(r"\b(?:create|make|start|set\s+up|add)\s+(?:(?:a|an|the|new)\s+)*project\b", text)
    if explicit_new_project:
        return "create_project"
    has_task = re.search(r"\btask(?:s)?\b", text) is not None or matches_task
    if has_task and re.search(r"\b(?:add|create|make|break\s+down|split|track)\b", text):
        return "create_project_task"
    if has_task and re.search(r"\b(?:update|edit|change|set|mark|complete|finish|rename)\b", text):
        return "update_project_task"
    if re.search(r"\b(?:crew\s+member|member\s+of\s+the\s+crew)\b", text):
        if re.search(r"\b(?:add|create|make)\b", text):
            return "create_crew_member"
        if re.search(r"\b(?:update|edit|change|rename|set)\b", text):
            return "update_crew_member"
    if re.search(r"\b(?:calendar\s+event|event|work\s+block|calendar)\b", text) and re.search(r"\b(?:schedule|book|propose)\b", text):
        return "propose_calendar_block"
    if has_project:
        if matches_project and re.search(r"\b(?:update|edit|change|set|mark|rename|make)\b", text):
            return "update_project"
        if names_project and create_verb:
            return "create_project"
        if re.search(r"\b(?:update|edit|change|set|mark|rename)\b", text):
            return "update_project"
    return None


def project_intake_missing_fields(content: str) -> list[str]:
    """Only a project name is required before Starship can prepare a proposal."""
    text = content.casefold()
    # "a new project" or "my project" describes a project; it does not name one.
    filler = {"a", "an", "the", "new", "my", "this", "that", "another", "one", "some", "your", "our", "creative", "big", "small", "side"}
    named_after = re.search(r"\bproject\s+(?:called|named|titled)\s+[\w'\"“]", text) or re.search(r"\bproject\s*[:\"“']\s*\w", text)
    named_before = any(word not in filler for word in re.findall(r"\b([\w'-]+)\s+project\b", text))
    return [] if named_after or named_before else ["project name"]


def project_intake_is_complete(content: str) -> bool:
    """Return true only when a create request states the core project choices."""
    return not project_intake_missing_fields(content)


def parse_text_tool_call(text: str, allowed_tools: list[str]) -> dict[str, Any] | None:
    """Safely recover a model's printed function-call syntax as structured arguments."""
    for name in sorted(set(allowed_tools), key=len, reverse=True):
        match = re.search(rf"\b{re.escape(name)}\s*\(", text)
        if not match:
            continue
        opening = text.find("(", match.start())
        depth, quote, escaped, closing = 0, None, False, None
        for index in range(opening, len(text)):
            char = text[index]
            if quote:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == quote:
                    quote = None
                continue
            if char in {"'", '"'}:
                quote = char
            elif char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
                if depth == 0:
                    closing = index + 1
                    break
        if closing is None:
            continue
        try:
            expression = ast.parse(text[match.start():closing], mode="eval").body
            if not isinstance(expression, ast.Call) or not isinstance(expression.func, ast.Name) or expression.func.id != name or expression.args:
                continue
            arguments = {keyword.arg: ast.literal_eval(keyword.value) for keyword in expression.keywords if keyword.arg is not None}
            if len(arguments) != len(expression.keywords):
                continue
            return {"id": "recovered-text-call", "name": name, "arguments": arguments}
        except (SyntaxError, ValueError, TypeError):
            continue
    return None


@dataclass
class Completion:
    text: str
    tool_calls: list[dict[str, Any]]
    provider: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0


def _ollama_endpoint(base_url: str) -> str:
    base = base_url.rstrip("/").removesuffix("/v1")
    return f"{base}/api/chat"


def _num_ctx() -> int:
    """Context window requested from Ollama on every call.

    Ollama's default (4096 tokens) is far smaller than a crew turn: the system
    prompt, project records, tool schemas and recent history together run to
    roughly 10k tokens, and Ollama silently drops whatever does not fit. Every
    call uses the same value so the model is not reloaded between callers.
    """
    try:
        return max(4096, int(os.getenv("OLLAMA_NUM_CTX", "16384")))
    except ValueError:
        return 16384


def _native_messages(messages: list[dict]) -> list[dict]:
    """Translate OpenAI-style chat history into Ollama's native message shape."""
    native = []
    for message in messages:
        item = {"role": message.get("role", "user"), "content": message.get("content") or ""}
        if message.get("tool_calls"):
            calls = []
            for call in message["tool_calls"]:
                function = call.get("function") or {}
                args = function.get("arguments") or {}
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except ValueError:
                        args = {}
                calls.append({"function": {"name": function.get("name", ""), "arguments": args}})
            item["tool_calls"] = calls
        native.append(item)
    return native


async def _call_ollama(base_url: str, model: str, messages: list[dict], timeout: httpx.Timeout, tool_schemas: list[dict], force_tool: str | None = None) -> Completion:
    request_messages = messages
    request_tools = tool_schemas
    if force_tool:
        # Ollama has no tool_choice. Offer only the requested tool and make
        # the instruction explicit.
        selected = [tool for tool in tool_schemas if tool.get("function", {}).get("name") == force_tool]
        if selected:
            request_tools = selected
            request_messages = [dict(message) for message in messages]
            directive = f"This is an explicit Starship change request. You must call the {force_tool} function now; do not answer in prose or choose another action. Use the current Starship records and the user's request to fill its arguments."
            system = next((message for message in request_messages if message.get("role") == "system"), None)
            if system:
                system["content"] = str(system.get("content", "")) + "\n\n" + directive
            else:
                request_messages.insert(0, {"role": "system", "content": directive})
    payload = {
        "model": model, "messages": _native_messages(request_messages), "tools": request_tools, "stream": False,
        # Qwen thinking models can put the whole answer in the reasoning
        # channel and leave content empty; Starship needs the answer text.
        "think": False,
        "options": {"temperature": 0.35, "num_ctx": _num_ctx()},
    }
    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await client.post(_ollama_endpoint(base_url), json=payload)
        response.raise_for_status()
    data = response.json()
    if data.get("prompt_eval_count", 0) >= payload["options"]["num_ctx"] - 64:
        log.warning("Ollama prompt filled the %s-token context; older context was dropped", payload["options"]["num_ctx"])
    message = data["message"]
    calls = []
    for index, call in enumerate(message.get("tool_calls") or []):
        function = call.get("function") or {}
        args = function.get("arguments", {})
        if isinstance(args, str):
            args = json.loads(args)
        calls.append({"id": call.get("id") or f"call_{index}", "name": function.get("name", ""), "arguments": args})
    return Completion(message.get("content") or "", calls, "ollama", model)


async def _count_anthropic_input_tokens(model: str, system: str, messages: list[dict], timeout: httpx.Timeout) -> int:
    """Use Anthropic's unbilled token counter before reserving the spend ceiling."""
    key = os.getenv("ANTHROPIC_API_KEY", "")
    if not key:
        raise RuntimeError("Anthropic is not configured")
    payload = {"model": model, "system": system, "messages": messages}
    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await client.post(
            "https://api.anthropic.com/v1/messages/count_tokens",
            headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
            json=payload,
        )
        response.raise_for_status()
    return int(response.json().get("input_tokens", 0))


async def claude_deep_review(model: str, system: str, messages: list[dict], timeout: httpx.Timeout, max_output_tokens: int) -> tuple[str, int, int]:
    """Run one tool-free Claude review and return text plus provider token usage."""
    key = os.getenv("ANTHROPIC_API_KEY", "")
    if not key:
        raise RuntimeError("Anthropic is not configured")
    payload = {"model": model, "max_tokens": max_output_tokens, "system": system, "messages": messages}
    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await client.post(
            "https://api.anthropic.com/v1/messages",
            headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
            json=payload,
        )
        response.raise_for_status()
    data = response.json()
    text = "\n".join(block.get("text", "") for block in data.get("content", []) if block.get("type") == "text").strip()
    usage = data.get("usage") or {}
    return text, int(usage.get("input_tokens", 0)), int(usage.get("output_tokens", 0))


def _anthropic_messages(messages: list[dict]) -> tuple[str, list[dict]]:
    """Translate OpenAI-style chat history (system, tool calls, tool results) into Anthropic's shape."""
    system = "\n\n".join(str(m.get("content") or "") for m in messages if m.get("role") == "system")
    converted: list[dict] = []
    pending_ids: list[str] = []

    def add(role: str, blocks: list[dict]) -> None:
        if not blocks:
            return
        if converted and converted[-1]["role"] == role:
            converted[-1]["content"].extend(blocks)
        else:
            converted.append({"role": role, "content": blocks})

    for message in messages:
        role = message.get("role")
        text = str(message.get("content") or "").strip()
        if role == "user":
            add("user", [{"type": "text", "text": text}] if text else [])
        elif role == "assistant":
            blocks = [{"type": "text", "text": text}] if text else []
            for index, call in enumerate(message.get("tool_calls") or []):
                function = call.get("function") or {}
                args = function.get("arguments") or {}
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except ValueError:
                        args = {}
                call_id = re.sub(r"[^A-Za-z0-9_-]", "_", str(call.get("id") or "")) or f"call_{len(converted)}_{index}"
                pending_ids.append(call_id)
                blocks.append({"type": "tool_use", "id": call_id, "name": function.get("name", ""), "input": args})
            add("assistant", blocks)
        elif role == "tool":
            call_id = re.sub(r"[^A-Za-z0-9_-]", "_", str(message.get("tool_call_id") or ""))
            if call_id not in pending_ids:
                call_id = pending_ids[0] if pending_ids else ""
            if call_id:
                pending_ids.remove(call_id)
                add("user", [{"type": "tool_result", "tool_use_id": call_id, "content": text or "{}"}])
    if converted and converted[0]["role"] != "user":
        converted.insert(0, {"role": "user", "content": [{"type": "text", "text": "(Earlier conversation follows.)"}]})
    return system, converted


async def claude_chat(model: str, messages: list[dict], tool_schemas: list[dict], timeout: httpx.Timeout,
                      max_output_tokens: int, force_tool: str | None = None) -> Completion:
    """One Claude chat turn with Starship's tools; writes still only become approval proposals."""
    key = os.getenv("ANTHROPIC_API_KEY", "")
    if not key:
        raise RuntimeError("Anthropic is not configured")
    system, converted = _anthropic_messages(messages)
    payload: dict[str, Any] = {"model": model, "max_tokens": max_output_tokens, "system": system, "messages": converted}
    if tool_schemas:
        payload["tools"] = [{"name": tool["function"]["name"], "description": tool["function"].get("description", ""),
                             "input_schema": tool["function"].get("parameters") or {"type": "object", "properties": {}}}
                            for tool in tool_schemas]
        # Current Claude models reject a forced tool_choice with a 400, so name the tool in the instructions instead.
        if force_tool and any(tool["name"] == force_tool for tool in payload["tools"]):
            payload["system"] = f"{system}\n\nMarcus's latest message calls for a change: respond by calling the {force_tool} tool."
    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await client.post(
            "https://api.anthropic.com/v1/messages",
            headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
            json=payload,
        )
        response.raise_for_status()
    data = response.json()
    text = "\n".join(block.get("text", "") for block in data.get("content", []) if block.get("type") == "text").strip()
    calls = [{"id": block.get("id", ""), "name": block.get("name", ""), "arguments": block.get("input") or {}}
             for block in data.get("content", []) if block.get("type") == "tool_use"]
    usage = data.get("usage") or {}
    return Completion(text, calls, "claude", model, int(usage.get("input_tokens", 0)), int(usage.get("output_tokens", 0)))


async def complete(member, messages: list[dict], tool_schemas: list[dict] | None = None, force_tool: str | None = None) -> Completion:
    """Use the configured local Ollama primary, then the local fallback only."""
    preferred = (member.backend or "ollama").strip().lower()
    tool_schemas = TOOLS if tool_schemas is None else tool_schemas
    member_model = member.model_name.strip()
    ollama_primary = os.getenv("OLLAMA_PRIMARY_URL", "http://127.0.0.1:11434")
    ollama_fallback = os.getenv("OLLAMA_FALLBACK_URL", "http://127.0.0.1:11434")
    primary_model = member_model if preferred == "ollama" and member_model and not member_model.lower().startswith("claude-") else os.getenv("OLLAMA_PRIMARY_MODEL", "qwen3.5:9b")
    fallback_model = os.getenv("OLLAMA_FALLBACK_MODEL", "qwen3.5:4b")
    timeout = httpx.Timeout(float(os.getenv("MODEL_TIMEOUT_SECONDS", "90")), connect=float(os.getenv("MODEL_CONNECT_TIMEOUT_SECONDS", "4")))
    attempts = [("primary", primary_model), ("fallback", fallback_model)]
    errors = []
    for kind, model in attempts:
        try:
            base = ollama_primary if kind == "primary" else ollama_fallback
            if kind == "fallback" and ollama_fallback.rstrip("/") == ollama_primary.rstrip("/") and fallback_model == primary_model:
                continue
            return await _call_ollama(base, model, messages, timeout, tool_schemas, force_tool)
        except (httpx.HTTPError, RuntimeError, KeyError, ValueError) as exc:
            errors.append(f"{kind}: {exc}")
    raise RuntimeError("No AI provider is currently available. Check Ollama connectivity and model settings." + (" " + " | ".join(errors) if os.getenv("AI_DEBUG_ERRORS") == "true" else ""))


def provider_status() -> dict:
    """Return non-secret model configuration for the settings UI."""
    def int_setting(name: str, default: int) -> int:
        try:
            return max(0, int(os.getenv(name, str(default))))
        except (TypeError, ValueError):
            return default

    def float_setting(name: str, default: float) -> float:
        try:
            return max(0.0, float(os.getenv(name, str(default))))
        except (TypeError, ValueError):
            return default

    return {
        "ollama_primary_url": os.getenv("OLLAMA_PRIMARY_URL", "http://127.0.0.1:11434"),
        "ollama_primary_model": os.getenv("OLLAMA_PRIMARY_MODEL", "qwen3.5:9b"),
        "ollama_fallback_url": os.getenv("OLLAMA_FALLBACK_URL", "http://127.0.0.1:11434"),
        "ollama_fallback_model": os.getenv("OLLAMA_FALLBACK_MODEL", "qwen3.5:4b"),
        "anthropic_configured": bool(os.getenv("ANTHROPIC_API_KEY")),
        "anthropic_model": "claude-sonnet-5-5",
        "anthropic_deep_review_enabled": os.getenv("ANTHROPIC_DEEP_REVIEW_ENABLED", "true").lower() == "true",
        "anthropic_daily_call_limit": int_setting("ANTHROPIC_DAILY_CALL_LIMIT", 60),
        "anthropic_monthly_call_limit": int_setting("ANTHROPIC_MONTHLY_CALL_LIMIT", 900),
        "anthropic_monthly_spend_limit_usd": float_setting("ANTHROPIC_MONTHLY_SPEND_LIMIT_USD", 15.0),
        "anthropic_max_input_tokens": max(1000, int_setting("ANTHROPIC_MAX_INPUT_TOKENS", 24000)),
        "anthropic_max_output_tokens": max(256, int_setting("ANTHROPIC_MAX_OUTPUT_TOKENS", 2000)),
    }
