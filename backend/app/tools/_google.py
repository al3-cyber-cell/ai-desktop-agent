"""Shared Google OAuth helper for Gmail + Calendar tools."""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from ..config import settings

SCOPES = [
    "https://www.googleapis.com/auth/gmail.modify",
    "https://www.googleapis.com/auth/calendar",
]


class GoogleAuthError(RuntimeError):
    pass


def _load_credentials() -> Credentials:
    token_path = settings.google_token_path
    creds_path = settings.google_credentials_path

    creds: Credentials | None = None
    if token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)

    if creds and creds.valid:
        return creds

    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        token_path.parent.mkdir(parents=True, exist_ok=True)
        token_path.write_text(creds.to_json())
        return creds

    if not creds_path.exists():
        raise GoogleAuthError(
            f"Google OAuth client file missing at {creds_path}. "
            "Download it from Google Cloud Console (OAuth client of type "
            "'Desktop app') and save it there, then re-run authorize_google."
        )

    flow = InstalledAppFlow.from_client_secrets_file(str(creds_path), SCOPES)
    creds = flow.run_local_server(port=0)
    token_path.parent.mkdir(parents=True, exist_ok=True)
    token_path.write_text(creds.to_json())
    return creds


@lru_cache(maxsize=4)
def get_service(api: str, version: str) -> Any:
    creds = _load_credentials()
    return build(api, version, credentials=creds, cache_discovery=False)


def clear_service_cache() -> None:
    get_service.cache_clear()


def auth_status() -> dict[str, Any]:
    token_path = settings.google_token_path
    creds_path = settings.google_credentials_path
    info: dict[str, Any] = {
        "credentials_present": creds_path.exists(),
        "token_present": token_path.exists(),
    }
    if token_path.exists():
        try:
            data = json.loads(token_path.read_text())
            info["scopes"] = data.get("scopes", [])
        except json.JSONDecodeError:
            info["token_error"] = "token.json is not valid JSON"
    return info
