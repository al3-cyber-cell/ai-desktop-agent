"""Google Calendar tools."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from ._google import GoogleAuthError, get_service
from .base import ToolSpec


def _service():
    try:
        return get_service("calendar", "v3")
    except GoogleAuthError as e:
        return {"error": str(e)}


async def calendar_list_events(
    time_min: str | None = None,
    time_max: str | None = None,
    max_results: int = 20,
    calendar_id: str = "primary",
) -> dict[str, Any]:
    """List upcoming events between time_min and time_max (ISO 8601)."""
    svc = _service()
    if isinstance(svc, dict):
        return svc
    now = datetime.now(UTC)
    t_min = time_min or now.isoformat()
    t_max = time_max or (now + timedelta(days=7)).isoformat()
    resp = (
        svc.events()
        .list(
            calendarId=calendar_id,
            timeMin=t_min,
            timeMax=t_max,
            maxResults=max(1, min(int(max_results), 50)),
            singleEvents=True,
            orderBy="startTime",
        )
        .execute()
    )
    events = []
    for e in resp.get("items", []) or []:
        events.append(
            {
                "id": e.get("id"),
                "summary": e.get("summary"),
                "location": e.get("location"),
                "start": e.get("start", {}).get("dateTime") or e.get("start", {}).get("date"),
                "end": e.get("end", {}).get("dateTime") or e.get("end", {}).get("date"),
                "attendees": [a.get("email") for a in e.get("attendees", []) or []],
                "html_link": e.get("htmlLink"),
            }
        )
    return {"calendar_id": calendar_id, "events": events}


async def calendar_create_event(
    summary: str,
    start: str,
    end: str,
    description: str | None = None,
    location: str | None = None,
    attendees: list[str] | None = None,
    calendar_id: str = "primary",
) -> dict[str, Any]:
    """Create a calendar event. ``start`` and ``end`` must be ISO 8601 timestamps."""
    svc = _service()
    if isinstance(svc, dict):
        return svc
    body: dict[str, Any] = {
        "summary": summary,
        "start": {"dateTime": start},
        "end": {"dateTime": end},
    }
    if description:
        body["description"] = description
    if location:
        body["location"] = location
    if attendees:
        body["attendees"] = [{"email": a} for a in attendees]
    created = svc.events().insert(calendarId=calendar_id, body=body).execute()
    return {
        "id": created.get("id"),
        "html_link": created.get("htmlLink"),
        "status": created.get("status"),
    }


TOOLS = [
    ToolSpec(
        name="calendar_list_events",
        description=(
            "List upcoming Google Calendar events. Defaults to the next 7 "
            "days on the primary calendar. time_min/time_max are ISO 8601 "
            "strings (e.g. '2025-01-01T00:00:00Z')."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "time_min": {"type": "string"},
                "time_max": {"type": "string"},
                "max_results": {"type": "integer", "default": 20},
                "calendar_id": {"type": "string", "default": "primary"},
            },
        },
        func=calendar_list_events,
    ),
    ToolSpec(
        name="calendar_create_event",
        description=(
            "Create a new Google Calendar event. start and end must be ISO "
            "8601 datetimes including timezone (e.g. '2025-01-02T15:00:00-05:00')."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "summary": {"type": "string"},
                "start": {"type": "string"},
                "end": {"type": "string"},
                "description": {"type": "string"},
                "location": {"type": "string"},
                "attendees": {"type": "array", "items": {"type": "string"}},
                "calendar_id": {"type": "string", "default": "primary"},
            },
            "required": ["summary", "start", "end"],
        },
        func=calendar_create_event,
    ),
]
