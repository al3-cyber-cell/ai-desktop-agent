"""Tool registry for the Claude agent.

Each tool module exposes a list of :class:`ToolSpec` entries. A ``ToolSpec``
bundles:
- the JSON schema (Claude ``input_schema``) describing inputs
- the async Python function that executes the tool

Register new tool modules in :data:`TOOL_MODULES` below.
"""

from __future__ import annotations

import inspect
from typing import Any

from .base import ToolFn, ToolSpec

__all__ = ["ToolFn", "ToolSpec", "call_tool", "load_tools"]


def _tool_modules():
    """Lazy import to avoid circular imports with tool submodules."""
    from . import calendar as calendar_tools
    from . import files as files_tools
    from . import gmail as gmail_tools
    from . import memory as memory_tools
    from . import system as system_tools
    from . import tasks as tasks_tools
    from . import web as web_tools

    return [
        web_tools,
        gmail_tools,
        calendar_tools,
        system_tools,
        files_tools,
        tasks_tools,
        memory_tools,
    ]


def load_tools() -> dict[str, ToolSpec]:
    tools: dict[str, ToolSpec] = {}
    for mod in _tool_modules():
        specs: list[ToolSpec] = getattr(mod, "TOOLS", [])
        for spec in specs:
            if spec.name in tools:
                raise ValueError(f"Duplicate tool name: {spec.name}")
            tools[spec.name] = spec
    return tools


async def call_tool(spec: ToolSpec, arguments: dict[str, Any]) -> Any:
    result = spec.func(**arguments)
    if inspect.isawaitable(result):
        result = await result
    return result
