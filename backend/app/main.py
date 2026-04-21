"""FastAPI application exposing the agent over HTTP + SSE."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import db
from .agent import Agent, AgentError
from .config import settings
from .tools._google import auth_status

logger = logging.getLogger(__name__)

app = FastAPI(title="AI Desktop Agent", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_agent: Agent | None = None


def get_agent() -> Agent:
    global _agent
    if _agent is None:
        try:
            _agent = Agent()
        except AgentError as e:
            raise HTTPException(status_code=503, detail=str(e)) from e
    return _agent


@app.on_event("startup")
def _startup() -> None:
    db.init_db()


class ChatRequest(BaseModel):
    conversation_id: str | None = None
    message: str


class ConversationCreate(BaseModel):
    title: str | None = None


@app.get("/api/health")
def health() -> dict[str, Any]:
    info: dict[str, Any] = {
        "status": "ok",
        "anthropic_key_set": bool(settings.anthropic_api_key),
        "model": settings.anthropic_model,
    }
    info["google"] = auth_status()
    return info


@app.get("/api/tools")
def list_tools() -> dict[str, Any]:
    agent = get_agent()
    return {"tools": [t.to_claude() for t in agent.tools.values()]}


@app.get("/api/conversations")
def conversations() -> dict[str, Any]:
    return {"conversations": db.list_conversations()}


@app.post("/api/conversations")
def create_conversation(body: ConversationCreate) -> dict[str, Any]:
    cid = db.create_conversation(title=body.title)
    return {"id": cid}


@app.get("/api/conversations/{conversation_id}/messages")
def get_messages(conversation_id: str) -> dict[str, Any]:
    return {"messages": db.load_messages(conversation_id)}


@app.post("/api/chat")
async def chat(body: ChatRequest) -> StreamingResponse:
    agent = get_agent()
    conversation_id = body.conversation_id or db.create_conversation()

    async def event_stream():
        yield _sse({"type": "conversation_id", "id": conversation_id})
        try:
            async for event in agent.run(conversation_id, body.message):
                yield _sse(event)
        except Exception as e:
            logger.exception("agent loop crashed")
            yield _sse({"type": "error", "content": str(e)})

    return StreamingResponse(event_stream(), media_type="text/event-stream")


def _sse(payload: dict[str, Any]) -> str:
    return f"data: {json.dumps(payload, default=str)}\n\n"


# Optional: serve the built frontend from the backend so a single process
# handles both. If `frontend/dist` doesn't exist (e.g. during dev), we skip.
_FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if _FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=str(_FRONTEND_DIST), html=True), name="frontend")
