"""Task / todo tools backed by SQLite."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from .. import db
from .base import ToolSpec


def _parse_due(due_at: str | None) -> float | None:
    if not due_at:
        return None
    try:
        dt = datetime.fromisoformat(due_at.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        return dt.timestamp()
    except ValueError:
        return None


async def add_task(title: str, notes: str | None = None, due_at: str | None = None) -> dict[str, Any]:
    due_ts = _parse_due(due_at)
    task_id = db.insert_task(title, notes=notes, due_at=due_ts)
    return {"id": task_id, "title": title, "status": "open"}


async def list_tasks(status: str | None = None) -> dict[str, Any]:
    if status and status not in ("open", "done", "cancelled"):
        return {"error": "status must be one of: open, done, cancelled"}
    tasks = db.fetch_tasks(status=status)
    return {"tasks": tasks}


async def complete_task(task_id: int) -> dict[str, Any]:
    ok = db.update_task_status(int(task_id), "done")
    return {"ok": ok, "id": task_id}


async def cancel_task(task_id: int) -> dict[str, Any]:
    ok = db.update_task_status(int(task_id), "cancelled")
    return {"ok": ok, "id": task_id}


TOOLS = [
    ToolSpec(
        name="add_task",
        description="Add a task to the user's todo list.",
        input_schema={
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "notes": {"type": "string"},
                "due_at": {
                    "type": "string",
                    "description": "Optional ISO 8601 datetime for the due date.",
                },
            },
            "required": ["title"],
        },
        func=add_task,
    ),
    ToolSpec(
        name="list_tasks",
        description="List the user's tasks, optionally filtered by status (open, done, cancelled).",
        input_schema={
            "type": "object",
            "properties": {"status": {"type": "string"}},
        },
        func=list_tasks,
    ),
    ToolSpec(
        name="complete_task",
        description="Mark a task as done.",
        input_schema={
            "type": "object",
            "properties": {"task_id": {"type": "integer"}},
            "required": ["task_id"],
        },
        func=complete_task,
    ),
    ToolSpec(
        name="cancel_task",
        description="Cancel a task.",
        input_schema={
            "type": "object",
            "properties": {"task_id": {"type": "integer"}},
            "required": ["task_id"],
        },
        func=cancel_task,
    ),
]
