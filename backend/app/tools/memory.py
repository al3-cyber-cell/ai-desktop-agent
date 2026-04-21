"""Long-term memory tools backed by SQLite."""

from __future__ import annotations

from typing import Any

from .. import db
from .base import ToolSpec


async def remember(key: str, value: str, tags: list[str] | None = None) -> dict[str, Any]:
    mid = db.upsert_memory(key, value, tags=tags)
    return {"id": mid, "key": key}


async def recall(query: str, limit: int = 10) -> dict[str, Any]:
    hits = db.search_memories(query, limit=limit)
    return {"query": query, "memories": hits}


async def list_all_memories(limit: int = 100) -> dict[str, Any]:
    return {"memories": db.list_memories(limit=limit)}


TOOLS = [
    ToolSpec(
        name="remember",
        description=(
            "Store a durable fact about the user or their preferences for "
            "future conversations. Use short, descriptive keys (e.g. "
            "'preferred_timezone', 'default_calendar')."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "key": {"type": "string"},
                "value": {"type": "string"},
                "tags": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["key", "value"],
        },
        func=remember,
    ),
    ToolSpec(
        name="recall",
        description="Search long-term memory for facts matching a query.",
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "limit": {"type": "integer", "default": 10},
            },
            "required": ["query"],
        },
        func=recall,
    ),
    ToolSpec(
        name="list_all_memories",
        description="List all stored long-term memories, newest first.",
        input_schema={
            "type": "object",
            "properties": {"limit": {"type": "integer", "default": 100}},
        },
        func=list_all_memories,
    ),
]
