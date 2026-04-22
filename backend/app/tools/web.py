"""Web search and page fetching tools."""

from __future__ import annotations

from typing import Any

import httpx
from bs4 import BeautifulSoup
from readability import Document

try:
    from ddgs import DDGS
except ImportError:  # pragma: no cover - fallback for older package name
    from duckduckgo_search import DDGS  # type: ignore

from .base import ToolSpec


async def web_search(query: str, max_results: int = 5) -> dict[str, Any]:
    """Search the web via DuckDuckGo and return top results."""
    max_results = max(1, min(int(max_results), 10))
    try:
        with DDGS() as ddgs:
            hits = list(ddgs.text(query, max_results=max_results))
    except Exception as e:  # pragma: no cover - network-dependent
        return {"error": f"search failed: {e}"}

    results = []
    for hit in hits:
        results.append(
            {
                "title": hit.get("title"),
                "url": hit.get("href") or hit.get("url"),
                "snippet": hit.get("body") or hit.get("snippet"),
            }
        )
    return {"query": query, "results": results}


async def web_fetch(url: str, max_chars: int = 8000) -> dict[str, Any]:
    """Fetch a URL and return readable text content."""
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (compatible; AIDesktopAgent/0.1; +https://example.com)"
        )
    }
    try:
        async with httpx.AsyncClient(
            timeout=20.0, follow_redirects=True, headers=headers
        ) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            html = resp.text
    except httpx.HTTPError as e:
        return {"error": f"fetch failed: {e}"}

    try:
        doc = Document(html)
        title = doc.short_title()
        content_html = doc.summary(html_partial=True)
        soup = BeautifulSoup(content_html, "lxml")
        text = soup.get_text(separator="\n", strip=True)
    except Exception:
        soup = BeautifulSoup(html, "lxml")
        title = soup.title.string if soup.title else url
        text = soup.get_text(separator="\n", strip=True)

    if len(text) > max_chars:
        text = text[:max_chars] + "\n...[truncated]"
    return {"url": url, "title": title, "content": text}


TOOLS = [
    ToolSpec(
        name="web_search",
        description=(
            "Search the public web using DuckDuckGo. Returns a list of result "
            "objects with title, url, and snippet. Use this to find URLs; then "
            "call web_fetch to read a specific page in depth."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query."},
                "max_results": {
                    "type": "integer",
                    "description": "Maximum number of results (1-10).",
                    "default": 5,
                },
            },
            "required": ["query"],
        },
        func=web_search,
    ),
    ToolSpec(
        name="web_fetch",
        description=(
            "Fetch a URL over HTTPS and return the main readable text "
            "content (with boilerplate/nav stripped). Use this to read the "
            "body of a page returned by web_search."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "Absolute URL to fetch."},
                "max_chars": {
                    "type": "integer",
                    "description": "Truncate content to this many characters.",
                    "default": 8000,
                },
            },
            "required": ["url"],
        },
        func=web_fetch,
    ),
]
