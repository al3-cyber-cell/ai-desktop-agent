"""Run the Google OAuth flow once to produce ``data/token.json``.

Before running:
1. Create an OAuth client of type "Desktop app" in Google Cloud Console.
2. Enable the Gmail API and Google Calendar API on that project.
3. Download the client JSON and save it at the repo root as ``credentials.json``
   (or set ``GOOGLE_CREDENTIALS_PATH``).
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.tools._google import _load_credentials  # noqa: E402


def main() -> None:
    creds = _load_credentials()
    print("Authorized. Scopes:", creds.scopes)
    print("Token saved via configured GOOGLE_TOKEN_PATH.")


if __name__ == "__main__":
    main()
