"""Claude-powered agent loop with tool use."""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from typing import Any

from anthropic import Anthropic, APIError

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
        key = api_key or settings.anthropic_api_key
        if not key:
            raise AgentError(
                "ANTHROPIC_API_KEY is not set. Add it to your .env or export it."
            )
        self.client = Anthropic(api_key=key)
        self.model = model or settings.anthropic_model
        self.tools: dict[str, ToolSpec] = load_tools()

    @property
    def tool_specs(self) -> list[dict[str, Any]]:
        return [t.to_claude() for t in self.tools.values()]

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
        - ``tool_use``: Claude invoked a tool
        - ``tool_result``: the tool returned a result
        - ``done``: final event with the stored messages
        - ``error``: something went wrong
        """
        max_iter = max_iterations or settings.max_tool_iterations

        history = db.load_messages(conversation_id)
        messages: list[dict[str, Any]] = []
        for m in history:
            if m["role"] in ("user", "assistant"):
                messages.append({"role": m["role"], "content": m["content"]})

        messages.append({"role": "user", "content": user_message})
        db.append_message(conversation_id, "user", user_message)
        db.touch_conversation(conversation_id)
        yield {"type": "user", "content": user_message}

        for _ in range(max_iter):
            try:
                resp = self.client.messages.create(
                    model=self.model,
                    max_tokens=4096,
                    system=SYSTEM_PROMPT,
                    tools=self.tool_specs,
                    messages=messages,
                )
            except APIError as e:
                logger.exception("Anthropic API error")
                yield {"type": "error", "content": f"Anthropic API error: {e}"}
                return

            assistant_blocks: list[dict[str, Any]] = []
            tool_uses: list[dict[str, Any]] = []
            for block in resp.content:
                if block.type == "text":
                    assistant_blocks.append({"type": "text", "text": block.text})
                    yield {"type": "assistant_text", "content": block.text}
                elif block.type == "tool_use":
                    tool_use_payload = {
                        "type": "tool_use",
                        "id": block.id,
                        "name": block.name,
                        "input": block.input,
                    }
                    assistant_blocks.append(tool_use_payload)
                    tool_uses.append(tool_use_payload)
                    yield {
                        "type": "tool_use",
                        "id": block.id,
                        "name": block.name,
                        "input": block.input,
                    }

            messages.append({"role": "assistant", "content": assistant_blocks})
            db.append_message(conversation_id, "assistant", assistant_blocks)

            if resp.stop_reason != "tool_use" or not tool_uses:
                yield {"type": "done"}
                return

            tool_results: list[dict[str, Any]] = []
            for tu in tool_uses:
                spec = self.tools.get(tu["name"])
                if spec is None:
                    result_payload = {"error": f"unknown tool: {tu['name']}"}
                else:
                    try:
                        result_payload = await call_tool(spec, tu["input"] or {})
                    except Exception as e:
                        logger.exception("Tool %s failed", tu["name"])
                        result_payload = {"error": f"{type(e).__name__}: {e}"}
                tool_results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": tu["id"],
                        "content": json.dumps(result_payload, default=str),
                    }
                )
                yield {
                    "type": "tool_result",
                    "tool_use_id": tu["id"],
                    "name": tu["name"],
                    "result": result_payload,
                }

            messages.append({"role": "user", "content": tool_results})
            db.append_message(conversation_id, "user", tool_results)

        yield {"type": "error", "content": f"Exceeded max iterations ({max_iter})"}
