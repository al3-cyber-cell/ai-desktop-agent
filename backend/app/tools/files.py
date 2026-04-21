"""Local filesystem tools: list dirs, read files (incl. PDF)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from pypdf import PdfReader

from .base import ToolSpec

MAX_READ_BYTES = 200_000


def _expand(path: str) -> Path:
    return Path(os.path.expanduser(path)).resolve()


async def list_dir(path: str = "~", show_hidden: bool = False) -> dict[str, Any]:
    """List files and folders at a path (defaults to home)."""
    p = _expand(path)
    if not p.exists():
        return {"error": f"path does not exist: {p}"}
    if not p.is_dir():
        return {"error": f"not a directory: {p}"}
    entries = []
    for child in sorted(p.iterdir(), key=lambda c: (not c.is_dir(), c.name.lower())):
        if not show_hidden and child.name.startswith("."):
            continue
        try:
            size = child.stat().st_size if child.is_file() else None
        except OSError:
            size = None
        entries.append(
            {
                "name": child.name,
                "is_dir": child.is_dir(),
                "size_bytes": size,
            }
        )
    return {"path": str(p), "entries": entries}


async def read_file(path: str, max_chars: int = 10000) -> dict[str, Any]:
    """Read a text file or extract text from a PDF."""
    p = _expand(path)
    if not p.exists():
        return {"error": f"file not found: {p}"}
    if not p.is_file():
        return {"error": f"not a file: {p}"}

    if p.suffix.lower() == ".pdf":
        try:
            reader = PdfReader(str(p))
            pages = []
            for page in reader.pages:
                pages.append(page.extract_text() or "")
            text = "\n\n".join(pages)
        except Exception as e:
            return {"error": f"pdf read failed: {e}"}
    else:
        try:
            size = p.stat().st_size
            if size > MAX_READ_BYTES:
                with p.open("rb") as f:
                    raw = f.read(MAX_READ_BYTES)
                text = raw.decode("utf-8", errors="replace") + "\n...[truncated]"
            else:
                text = p.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            return {"error": f"read failed: {e}"}

    if len(text) > max_chars:
        text = text[:max_chars] + "\n...[truncated]"
    return {"path": str(p), "content": text}


TOOLS = [
    ToolSpec(
        name="list_dir",
        description="List entries in a directory on the user's machine.",
        input_schema={
            "type": "object",
            "properties": {
                "path": {"type": "string", "default": "~"},
                "show_hidden": {"type": "boolean", "default": False},
            },
        },
        func=list_dir,
    ),
    ToolSpec(
        name="read_file",
        description=(
            "Read a text file or extract text from a PDF on the user's "
            "machine. Supports ~ for home directory."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "max_chars": {"type": "integer", "default": 10000},
            },
            "required": ["path"],
        },
        func=read_file,
    ),
]
