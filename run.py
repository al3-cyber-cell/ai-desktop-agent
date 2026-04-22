"""Desktop launcher: starts the FastAPI backend and opens a pywebview window.

Usage
-----
    python run.py                 # desktop app (pywebview window)
    python run.py --no-window     # headless: just serve the API + UI at the URL
"""

from __future__ import annotations

import argparse
import sys
import threading
import time
from pathlib import Path

import uvicorn

REPO_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.config import settings  # noqa: E402
from app.db import init_db  # noqa: E402


def _run_server() -> None:
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=False,
        log_level="info",
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--no-window",
        action="store_true",
        help="Run server only; don't open a desktop window.",
    )
    args = parser.parse_args()

    init_db()

    url = f"http://{settings.host}:{settings.port}/"

    if args.no_window:
        print(f"Serving at {url}  (Ctrl+C to quit)")
        _run_server()
        return

    server_thread = threading.Thread(target=_run_server, daemon=True)
    server_thread.start()

    # Wait briefly for uvicorn to bind.
    time.sleep(1.0)

    try:
        import webview  # pywebview
    except ImportError:
        print(
            "pywebview is not installed; falling back to headless mode at "
            f"{url}. Install with: pip install pywebview"
        )
        server_thread.join()
        return

    webview.create_window("AI Desktop Agent", url, width=1100, height=780)
    webview.start()


if __name__ == "__main__":
    main()
