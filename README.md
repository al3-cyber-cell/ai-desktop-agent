# AI Desktop Agent

A local, OpenAI-powered AI agent (default model: `gpt-5`) that runs on your
machine with a native desktop window. It can:

- 💬 Chat with long-term memory
- 🔎 Search the web and read pages
- 📧 Send and read Gmail
- 📅 Read and create Google Calendar events
- 🖥️ Open apps and run safe shell commands on your computer
- 📂 Read files and PDFs on your computer
- ✅ Manage a todo / task list

Everything runs locally. Your OpenAI API key, Google tokens, and chat history
stay on your machine.

---

## Quickstart

### 1. Clone and install

```bash
git clone https://github.com/al3-cyber-cell/ai-desktop-agent.git
cd ai-desktop-agent

# Backend (Python 3.11+)
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e backend

# Frontend (Node 20+)
cd frontend && npm install && npm run build && cd ..
```

### 2. Configure

```bash
cp .env.example .env
# edit .env and paste your OPENAI_API_KEY
```

Get an OpenAI API key at <https://platform.openai.com/api-keys>. The default
model is `gpt-5`; override via `OPENAI_MODEL` in `.env`.

### 3. (Optional) Authorize Google

For Gmail and Calendar tools:

1. In [Google Cloud Console](https://console.cloud.google.com/), create a new
   project.
2. Enable **Gmail API** and **Google Calendar API** on the project.
3. Go to **APIs & Services → OAuth consent screen** and configure it (User type:
   External, test users: add your own email).
4. Go to **APIs & Services → Credentials → Create Credentials → OAuth client
   ID → Desktop app**. Download the JSON and save it as `./credentials.json`
   at the repo root.
5. Run the one-time auth flow:

   ```bash
   python scripts/authorize_google.py
   ```

   A browser window opens — log in and grant access. A `data/token.json` is
   written. You only need to do this once.

You can skip this step if you don't want email/calendar features yet. The other
tools (web, files, apps, tasks, memory) will still work.

### 4. Run the desktop app

```bash
python run.py
```

A native window opens with the chat UI. Closing the window stops the agent.

Alternative: `python run.py --no-window` to just serve at
<http://127.0.0.1:8765/> and open it in any browser.

---

## Development

Run backend and frontend separately for hot reload:

```bash
# Terminal 1 (backend, auto-reload)
uvicorn app.main:app --reload --app-dir backend --port 8765

# Terminal 2 (frontend dev server with proxy → backend)
cd frontend && npm run dev
# open http://localhost:5173
```

Lint / typecheck:

```bash
# Backend
cd backend && ruff check .

# Frontend
cd frontend && npm run lint && npm run typecheck
```

---

## Architecture

```
┌──────────────────┐     HTTP / SSE     ┌────────────────────┐
│  pywebview or    │ ─────────────────► │  FastAPI (uvicorn) │
│  Chrome tab (UI) │                    │  localhost:8765    │
└──────────────────┘                    └─────────┬──────────┘
                                                  │
                                        ┌─────────▼──────────┐
                                        │  Agent loop        │
                                        │  (OpenAI API +     │
                                        │   function calling)│
                                        └─────────┬──────────┘
                                                  │
      ┌───────────────┬───────────────┬───────────┼───────────────┬───────────────┐
      ▼               ▼               ▼           ▼               ▼               ▼
   web tools       gmail / cal     open_app    files (+PDF)    tasks           memory
   (ddgs +         (Google API     run_shell   list_dir        SQLite          SQLite
    readability)    + OAuth)       (allowlist)  read_file      (todos)         (facts)
```

### Tools available to the agent

| Tool | Purpose |
|---|---|
| `web_search`, `web_fetch` | DuckDuckGo search + readable page extraction |
| `gmail_search`, `gmail_read`, `gmail_send` | Search / read / send email |
| `calendar_list_events`, `calendar_create_event` | Read & create calendar events |
| `open_app`, `open_url`, `run_shell` | Launch apps, open URLs, run allowlisted shell commands |
| `list_dir`, `read_file` | Browse files and read text/PDFs |
| `add_task`, `list_tasks`, `complete_task`, `cancel_task` | Todo management |
| `remember`, `recall`, `list_all_memories` | Long-term memory |

Add your own tool by creating a module in `backend/app/tools/` that exposes a
`TOOLS: list[ToolSpec]` and registering it in `tools/__init__.py::TOOL_MODULES`.

### Safety notes

- `run_shell` is restricted to a conservative allowlist by default. Set
  `ALLOW_ARBITRARY_SHELL=1` in `.env` to lift the restriction.
- OAuth tokens are stored in `data/token.json` on your local machine only.
- Chat history, tasks, and memories are stored in `data/agent.db` (SQLite).
- The backend binds to `127.0.0.1` by default — it is not reachable from the
  network.

---

## License

MIT
