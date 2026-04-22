"""OpenAI-powered agent loop with tool use."""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from typing import Any

from openai import APIError, OpenAI

from . import db
from .config import settings
from .tools import ToolSpec, call_tool, load_tools

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are Alain's personal desktop AI agent. You have access to
a set of tools that let you search the web, read web pages, send and read Gmail,
manage Google Calendar events, open local applications, run safe shell commands,
read files on the local machine, manage a todo list, and store long-term memory
about the user.

Guidelines:
- Prefer concrete action via tools over long explanations. If the user asks you
  to do something (open an app, send an email, add a task, schedule a meeting),
  call the appropriate tool.
- Before sending an email or creating a calendar event, confirm the final
  recipient/subject/time with the user unless they already gave all details.
- When the user tells you a durable fact about themselves or their preferences
  (preferred timezone, work email, common contacts, favorite apps), call the
  `remember` tool to store it.
- At the start of tasks that might benefit from context, you may call `recall`
  to look up prior facts.
- Be concise. Avoid filler. When reporting results of tool calls, summarise in
  a few lines with the key info + any relevant links.
- You are running LOCALLY on the user's machine. `open_app`, `run_shell`, and
  file tools act on the user's actual system.
"""


class AgentError(RuntimeError):
    pass


class Agent:
    def __init__(self, api_key: str | None = None, model: str | None = None) -> None:
        key = api_key or settings.openai_api_key
        if not key:
            raise AgentError(
                "OPENAI_API_KEY is not set. Add it to your .env or export it."
            )
        client_kwargs: dict[str, Any] = {"api_key": key}
        if settings.openai_base_url:
            client_kwargs["base_url"] = settings.openai_base_url
        self.client = OpenAI(**client_kwargs)
        self.model = model or settings.openai_model
        self.tools: dict[str, ToolSpec] = load_tools()

    @property
    def tool_specs(self) -> list[dict[str, Any]]:
        return [t.to_openai() for t in self.tools.values()]

    async def run(
        self,
        conversation_id: str,
        user_message: str,
        max_iterations: int | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        """Run one turn of the agent, yielding event dicts for the frontend.

        Events have a ``type`` of one of:
        - ``user``: the input user message (echoed for persistence)
        - ``assistant_text``: a chunk of assistant text
        - ``tool_use``: model invoked a tool
        - ``tool_result``: the tool returned a result
        - ``done``: final event
        - ``error``: something went wrong
        """
        max_iter = max_iterations or settings.max_tool_iterations

        # Rebuild OpenAI-format message history from SQLite. We store each
        # assistant turn (possibly with tool_calls) and each tool result as
        # its own row so the chain reconstructs faithfully across restarts.
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": SYSTEM_PROMPT}
        ]
        for m in db.load_messages(conversation_id):
            messages.append(_rehydrate_message(m["role"], m["content"]))

        messages.append({"role": "user", "content": user_message})
        db.append_message(conversation_id, "user", user_message)
        db.touch_conversation(conversation_id)
        yield {"type": "user", "content": user_message}

        for _ in range(max_iter):
            try:
                resp = self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    tools=self.tool_specs,
                )
            except APIError as e:
                logger.exception("OpenAI API error")
                yield {"type": "error", "content": f"OpenAI API error: {e}"}
                return

            choice = resp.choices[0]
            msg = choice.message

            assistant_record: dict[str, Any] = {
                "role": "assistant",
                "content": msg.content or "",
            }

            if msg.content:
                yield {"type": "assistant_text", "content": msg.content}

            tool_calls = msg.tool_calls or []
            if tool_calls:
                assistant_record["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in tool_calls
                ]

            messages.append(assistant_record)
            db.append_message(conversation_id, "assistant", assistant_record)

            for tc in tool_calls:
                yield {
                    "type": "tool_use",
                    "id": tc.id,
                    "name": tc.function.name,
                    "input": _safe_json(tc.function.arguments),
                }

            if not tool_calls:
                yield {"type": "done"}
                return

            for tc in tool_calls:
                name = tc.function.name
                args = _safe_json(tc.function.arguments) or {}
                spec = self.tools.get(name)
                if spec is None:
                    result_payload: Any = {"error": f"unknown tool: {name}"}
                else:
                    try:
                        result_payload = await call_tool(spec, args)
                    except Exception as e:  # pragma: no cover - surfaced to UI
                        logger.exception("Tool %s failed", name)
                        result_payload = {"error": f"{type(e).__name__}: {e}"}

                tool_msg = {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "name": name,
                    "content": json.dumps(result_payload, default=str),
                }
                messages.append(tool_msg)
                db.append_message(conversation_id, "tool", tool_msg)

                yield {
                    "type": "tool_result",
                    "tool_use_id": tc.id,
                    "name": name,
                    "result": result_payload,
                }

        yield {"type": "done"}


def _safe_json(raw: str | None) -> Any:
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return {"_raw": raw}


def _rehydrate_message(role: str, content: Any) -> dict[str, Any]:
    """Convert a stored row back into an OpenAI chat-completions message."""
    if role == "user":
        # User rows always stored as plain text.
        if isinstance(content, str):
            return {"role": "user", "content": content}
        return {"role": "user", "content": json.dumps(content, default=str)}

    if role == "assistant":
        # Assistant rows are stored as the full assistant_record dict.
        if isinstance(content, dict) and content.get("role") == "assistant":
            # Strip any keys OpenAI doesn't accept on replay.
            out: dict[str, Any] = {
                "role": "assistant",
                "content": content.get("content") or "",
            }
            if content.get("tool_calls"):
                out["tool_calls"] = content["tool_calls"]
            return out
        return {"role": "assistant", "content": str(content) if content else ""}

    if role == "tool":
        if isinstance(content, dict):
            return {
                "role": "tool",
                "tool_call_id": content.get("tool_call_id", ""),
                "content": content.get("content", ""),
            }
        return {"role": "tool", "tool_call_id": "", "content": str(content)}

    # Fallback — treat as user.
    return {"role": "user", "content": str(content)}
