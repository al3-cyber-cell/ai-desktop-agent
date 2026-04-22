"""Local system tools: open apps, run shell commands."""

from __future__ import annotations

import asyncio
import platform
import shlex
import shutil
import subprocess
from typing import Any

from ..config import settings
from .base import ToolSpec


async def open_app(name: str) -> dict[str, Any]:
    """Open a native application by name on the user's OS.

    Examples of accepted ``name`` values:
    - macOS: ``Safari``, ``Google Chrome``, ``Visual Studio Code``, ``Notes``
    - Linux: ``firefox``, ``code``, ``gnome-terminal``
    - Windows: ``notepad``, ``explorer``, ``msedge``
    """
    system = platform.system()
    try:
        if system == "Darwin":
            proc = await asyncio.create_subprocess_exec("open", "-a", name)
            await proc.wait()
            if proc.returncode != 0:
                return {"ok": False, "error": f"`open -a {name}` exited {proc.returncode}"}
        elif system == "Windows":
            subprocess.Popen(["cmd", "/c", "start", "", name], shell=False)
        else:  # Linux / other POSIX
            exe = shutil.which(name)
            if exe:
                subprocess.Popen([exe])
            else:
                # fall back to xdg-open for desktop entries / files / URLs
                proc = await asyncio.create_subprocess_exec("xdg-open", name)
                await proc.wait()
                if proc.returncode != 0:
                    return {
                        "ok": False,
                        "error": f"xdg-open {name} exited {proc.returncode}",
                    }
        return {"ok": True, "name": name, "platform": system}
    except FileNotFoundError as e:
        return {"ok": False, "error": f"command not found: {e}"}
    except Exception as e:  # pragma: no cover - platform dependent
        return {"ok": False, "error": str(e)}


async def open_url(url: str) -> dict[str, Any]:
    """Open a URL in the user's default web browser."""
    system = platform.system()
    try:
        if system == "Darwin":
            proc = await asyncio.create_subprocess_exec("open", url)
        elif system == "Windows":
            subprocess.Popen(["cmd", "/c", "start", "", url], shell=False)
            return {"ok": True, "url": url}
        else:
            proc = await asyncio.create_subprocess_exec("xdg-open", url)
        await proc.wait()
        return {"ok": proc.returncode == 0, "url": url}
    except Exception as e:  # pragma: no cover
        return {"ok": False, "error": str(e)}


# Commands allowed without ALLOW_ARBITRARY_SHELL=1. Kept conservative on purpose.
SAFE_COMMANDS = {
    "ls", "pwd", "date", "whoami", "uname", "echo", "cat", "head", "tail",
    "which", "df", "du", "free", "uptime", "hostname", "python", "python3",
    "node", "npm", "git", "grep", "find", "wc", "sort", "uniq",
}


async def run_shell(command: str, timeout_seconds: int = 30) -> dict[str, Any]:
    """Run a shell command on the user's machine and return stdout/stderr.

    For safety, only a small allowlist of commands is permitted unless the
    user has set ``ALLOW_ARBITRARY_SHELL=1`` in their environment.
    """
    try:
        tokens = shlex.split(command)
    except ValueError as e:
        return {"ok": False, "error": f"parse error: {e}"}
    if not tokens:
        return {"ok": False, "error": "empty command"}

    if not settings.allow_arbitrary_shell:
        head = tokens[0].split("/")[-1]
        if head not in SAFE_COMMANDS:
            return {
                "ok": False,
                "error": (
                    f"command '{head}' is not in the safe allowlist. "
                    "Set ALLOW_ARBITRARY_SHELL=1 to enable arbitrary commands."
                ),
            }

    try:
        proc = await asyncio.create_subprocess_exec(
            *tokens,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout_seconds)
        except TimeoutError:
            proc.kill()
            return {"ok": False, "error": f"timeout after {timeout_seconds}s"}
    except FileNotFoundError:
        return {"ok": False, "error": f"command not found: {tokens[0]}"}

    out = stdout.decode("utf-8", errors="replace")
    err = stderr.decode("utf-8", errors="replace")
    return {
        "ok": proc.returncode == 0,
        "returncode": proc.returncode,
        "stdout": out[-4000:],
        "stderr": err[-2000:],
    }


TOOLS = [
    ToolSpec(
        name="open_app",
        description=(
            "Launch a desktop application on the user's local machine by "
            "name. Uses 'open -a' on macOS, the system PATH on Linux, and "
            "'start' on Windows."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Application name."},
            },
            "required": ["name"],
        },
        func=open_app,
    ),
    ToolSpec(
        name="open_url",
        description="Open a URL in the user's default web browser.",
        input_schema={
            "type": "object",
            "properties": {"url": {"type": "string"}},
            "required": ["url"],
        },
        func=open_url,
    ),
    ToolSpec(
        name="run_shell",
        description=(
            "Run a shell command on the user's local machine. Limited to a "
            "safe allowlist unless the user has explicitly enabled arbitrary "
            "shell access. Returns stdout, stderr, and exit code."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "command": {"type": "string"},
                "timeout_seconds": {"type": "integer", "default": 30},
            },
            "required": ["command"],
        },
        func=run_shell,
    ),
]
