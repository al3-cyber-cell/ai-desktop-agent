"""Gmail tools: search, read, and send email via Google API."""

from __future__ import annotations

import base64
from email.message import EmailMessage
from typing import Any

from ._google import GoogleAuthError, get_service
from .base import ToolSpec


def _ensure_service():
    try:
        return get_service("gmail", "v1")
    except GoogleAuthError as e:
        return {"error": str(e)}


def _extract_body(payload: dict[str, Any]) -> str:
    if not payload:
        return ""
    mime = payload.get("mimeType", "")
    body = payload.get("body", {})
    data = body.get("data")
    if data and mime.startswith("text/"):
        try:
            return base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")
        except Exception:
            return ""
    for part in payload.get("parts", []) or []:
        text = _extract_body(part)
        if text:
            return text
    return ""


async def gmail_search(query: str, max_results: int = 10) -> dict[str, Any]:
    """Search Gmail using Gmail search syntax (e.g. ``from:x is:unread``)."""
    svc = _ensure_service()
    if isinstance(svc, dict):
        return svc
    max_results = max(1, min(int(max_results), 50))
    resp = (
        svc.users()
        .messages()
        .list(userId="me", q=query, maxResults=max_results)
        .execute()
    )
    messages = resp.get("messages", []) or []
    items = []
    for m in messages:
        full = (
            svc.users()
            .messages()
            .get(userId="me", id=m["id"], format="metadata", metadataHeaders=["From", "Subject", "Date"])
            .execute()
        )
        headers = {h["name"]: h["value"] for h in full.get("payload", {}).get("headers", [])}
        items.append(
            {
                "id": m["id"],
                "thread_id": full.get("threadId"),
                "from": headers.get("From"),
                "subject": headers.get("Subject"),
                "date": headers.get("Date"),
                "snippet": full.get("snippet"),
            }
        )
    return {"query": query, "messages": items}


async def gmail_read(message_id: str) -> dict[str, Any]:
    """Fetch full body + headers of a Gmail message by id."""
    svc = _ensure_service()
    if isinstance(svc, dict):
        return svc
    full = svc.users().messages().get(userId="me", id=message_id, format="full").execute()
    headers = {h["name"]: h["value"] for h in full.get("payload", {}).get("headers", [])}
    body = _extract_body(full.get("payload", {}))
    return {
        "id": message_id,
        "from": headers.get("From"),
        "to": headers.get("To"),
        "subject": headers.get("Subject"),
        "date": headers.get("Date"),
        "snippet": full.get("snippet"),
        "body": body,
    }


async def gmail_send(
    to: str,
    subject: str,
    body: str,
    cc: str | None = None,
    bcc: str | None = None,
) -> dict[str, Any]:
    """Send a plaintext email from the authenticated Gmail account."""
    svc = _ensure_service()
    if isinstance(svc, dict):
        return svc
    msg = EmailMessage()
    msg["To"] = to
    msg["Subject"] = subject
    if cc:
        msg["Cc"] = cc
    if bcc:
        msg["Bcc"] = bcc
    msg.set_content(body)
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode("utf-8")
    sent = svc.users().messages().send(userId="me", body={"raw": raw}).execute()
    return {"id": sent.get("id"), "thread_id": sent.get("threadId"), "status": "sent"}


TOOLS = [
    ToolSpec(
        name="gmail_search",
        description=(
            "Search the authenticated user's Gmail using standard Gmail "
            "search operators (e.g. 'from:alice@example.com is:unread newer_than:7d'). "
            "Returns a list of message metadata with ids, subject, from, and a snippet."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Gmail search query."},
                "max_results": {"type": "integer", "default": 10},
            },
            "required": ["query"],
        },
        func=gmail_search,
    ),
    ToolSpec(
        name="gmail_read",
        description=(
            "Read the full text body and headers of a Gmail message. Use "
            "the message id returned from gmail_search."
        ),
        input_schema={
            "type": "object",
            "properties": {"message_id": {"type": "string"}},
            "required": ["message_id"],
        },
        func=gmail_read,
    ),
    ToolSpec(
        name="gmail_send",
        description=(
            "Send a plaintext email from the authenticated Gmail account. "
            "Use this only after explicit user approval or a clear user "
            "instruction containing all recipient / subject / body info."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "to": {"type": "string", "description": "Recipient email address."},
                "subject": {"type": "string"},
                "body": {"type": "string"},
                "cc": {"type": "string"},
                "bcc": {"type": "string"},
            },
            "required": ["to", "subject", "body"],
        },
        func=gmail_send,
    ),
]
