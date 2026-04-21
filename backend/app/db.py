"""SQLite persistence for chat history, tasks, and long-term memory."""

from __future__ import annotations

import json
import sqlite3
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    title TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at REAL NOT NULL,
    FOREIGN KEY (conversation_id) REFERENCES conversations(id)
);

CREATE INDEX IF NOT EXISTS idx_messages_conversation
    ON messages(conversation_id, id);

CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    notes TEXT,
    due_at REAL,
    status TEXT NOT NULL DEFAULT 'open',
    created_at REAL NOT NULL,
    completed_at REAL
);

CREATE TABLE IF NOT EXISTS memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key TEXT NOT NULL,
    value TEXT NOT NULL,
    tags TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_memories_key ON memories(key);
"""


def _connect(db_path: Path | None = None) -> sqlite3.Connection:
    path = db_path or settings.db_path
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.executescript(SCHEMA)


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    conn = _connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# Conversations -------------------------------------------------------------


def create_conversation(title: str | None = None) -> str:
    cid = uuid.uuid4().hex
    now = time.time()
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO conversations(id, title, created_at, updated_at) VALUES (?,?,?,?)",
            (cid, title or "New chat", now, now),
        )
    return cid


def touch_conversation(conversation_id: str, title: str | None = None) -> None:
    with get_conn() as conn:
        if title is not None:
            conn.execute(
                "UPDATE conversations SET updated_at=?, title=? WHERE id=?",
                (time.time(), title, conversation_id),
            )
        else:
            conn.execute(
                "UPDATE conversations SET updated_at=? WHERE id=?",
                (time.time(), conversation_id),
            )


def list_conversations() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, title, created_at, updated_at FROM conversations ORDER BY updated_at DESC"
        ).fetchall()
    return [dict(r) for r in rows]


def append_message(conversation_id: str, role: str, content: Any) -> None:
    payload = content if isinstance(content, str) else json.dumps(content)
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO messages(conversation_id, role, content, created_at) VALUES (?,?,?,?)",
            (conversation_id, role, payload, time.time()),
        )


def load_messages(conversation_id: str) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT role, content, created_at FROM messages WHERE conversation_id=? ORDER BY id ASC",
            (conversation_id,),
        ).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        content_raw = r["content"]
        try:
            content = json.loads(content_raw)
        except (json.JSONDecodeError, TypeError):
            content = content_raw
        out.append({"role": r["role"], "content": content, "created_at": r["created_at"]})
    return out


# Tasks ---------------------------------------------------------------------


def insert_task(title: str, notes: str | None = None, due_at: float | None = None) -> int:
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO tasks(title, notes, due_at, status, created_at) VALUES (?,?,?,?,?)",
            (title, notes, due_at, "open", time.time()),
        )
        return int(cur.lastrowid or 0)


def update_task_status(task_id: int, status: str) -> bool:
    completed_at = time.time() if status == "done" else None
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE tasks SET status=?, completed_at=? WHERE id=?",
            (status, completed_at, task_id),
        )
        return cur.rowcount > 0


def fetch_tasks(status: str | None = None) -> list[dict[str, Any]]:
    with get_conn() as conn:
        if status:
            rows = conn.execute(
                "SELECT * FROM tasks WHERE status=? ORDER BY created_at DESC", (status,)
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM tasks ORDER BY created_at DESC").fetchall()
    return [dict(r) for r in rows]


# Memories ------------------------------------------------------------------


def upsert_memory(key: str, value: str, tags: list[str] | None = None) -> int:
    now = time.time()
    tags_str = ",".join(tags) if tags else None
    with get_conn() as conn:
        row = conn.execute("SELECT id FROM memories WHERE key=?", (key,)).fetchone()
        if row:
            conn.execute(
                "UPDATE memories SET value=?, tags=?, updated_at=? WHERE id=?",
                (value, tags_str, now, row["id"]),
            )
            return int(row["id"])
        cur = conn.execute(
            "INSERT INTO memories(key, value, tags, created_at, updated_at) VALUES (?,?,?,?,?)",
            (key, value, tags_str, now, now),
        )
        return int(cur.lastrowid or 0)


def search_memories(query: str, limit: int = 20) -> list[dict[str, Any]]:
    like = f"%{query}%"
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT * FROM memories
               WHERE key LIKE ? OR value LIKE ? OR IFNULL(tags,'') LIKE ?
               ORDER BY updated_at DESC LIMIT ?""",
            (like, like, like, limit),
        ).fetchall()
    return [dict(r) for r in rows]


def list_memories(limit: int = 100) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM memories ORDER BY updated_at DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]
