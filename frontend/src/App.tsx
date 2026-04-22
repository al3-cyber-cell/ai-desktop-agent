import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";

type MessageBlock =
  | { kind: "user"; text: string }
  | { kind: "assistant"; text: string }
  | { kind: "tool_use"; name: string; input: unknown; id: string }
  | { kind: "tool_result"; name: string; result: unknown; tool_use_id: string }
  | { kind: "error"; text: string };

type Conversation = {
  id: string;
  title: string | null;
  updated_at: number;
};

type Health = {
  status: string;
  openai_key_set: boolean;
  model: string;
  google: {
    credentials_present: boolean;
    token_present: boolean;
  };
};

const HINTS = [
  "Open Gmail and show me unread emails from today",
  "Search the web for the weather in Kigali and summarize",
  "Add a task: prepare demo slides, due tomorrow",
  "What's on my Google Calendar this week?",
  "Open my default browser to github.com/al3-cyber-cell",
];

export default function App() {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [currentId, setCurrentId] = useState<string | null>(null);
  const [messages, setMessages] = useState<MessageBlock[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [health, setHealth] = useState<Health | null>(null);
  const scrollRef = useRef<HTMLDivElement | null>(null);

  const refreshHealth = async () => {
    try {
      const r = await fetch("/api/health");
      setHealth(await r.json());
    } catch {
      /* ignore */
    }
  };

  const refreshConversations = async () => {
    try {
      const r = await fetch("/api/conversations");
      const data = await r.json();
      setConversations(data.conversations || []);
    } catch {
      /* ignore */
    }
  };

  useEffect(() => {
    refreshHealth();
    refreshConversations();
  }, []);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages]);

  const loadConversation = async (id: string) => {
    setCurrentId(id);
    try {
      const r = await fetch(`/api/conversations/${id}/messages`);
      const data = await r.json();
      const blocks: MessageBlock[] = [];
      for (const m of data.messages || []) {
        if (m.role === "user") {
          if (typeof m.content === "string") {
            blocks.push({ kind: "user", text: m.content });
          }
        } else if (m.role === "assistant" && m.content && typeof m.content === "object") {
          const c = m.content as {
            content?: string;
            tool_calls?: Array<{
              id: string;
              function: { name: string; arguments: string };
            }>;
          };
          if (c.content) {
            blocks.push({ kind: "assistant", text: c.content });
          }
          for (const tc of c.tool_calls || []) {
            let input: unknown = {};
            try {
              input = JSON.parse(tc.function.arguments || "{}");
            } catch {
              input = { _raw: tc.function.arguments };
            }
            blocks.push({
              kind: "tool_use",
              name: tc.function.name,
              input,
              id: tc.id,
            });
          }
        } else if (m.role === "tool" && m.content && typeof m.content === "object") {
          const c = m.content as {
            tool_call_id?: string;
            name?: string;
            content?: string;
          };
          let result: unknown = c.content;
          try {
            result = JSON.parse(c.content || "");
          } catch {
            /* leave as string */
          }
          blocks.push({
            kind: "tool_result",
            name: c.name || "",
            result,
            tool_use_id: c.tool_call_id || "",
          });
        }
      }
      setMessages(blocks);
    } catch {
      setMessages([]);
    }
  };

  const startNew = () => {
    setCurrentId(null);
    setMessages([]);
  };

  const send = async (text: string) => {
    if (!text.trim() || loading) return;
    setLoading(true);
    setMessages((prev) => [...prev, { kind: "user", text }]);
    setInput("");

    try {
      const resp = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ conversation_id: currentId, message: text }),
      });
      if (!resp.ok || !resp.body) {
        const msg = `HTTP ${resp.status}: ${await resp.text()}`;
        setMessages((prev) => [...prev, { kind: "error", text: msg }]);
        return;
      }
      const reader = resp.body.getReader();
      const decoder = new TextDecoder();
      let buf = "";
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        const parts = buf.split("\n\n");
        buf = parts.pop() || "";
        for (const part of parts) {
          if (!part.startsWith("data: ")) continue;
          const json = part.slice(6).trim();
          if (!json) continue;
          let ev: { type: string; [k: string]: unknown };
          try {
            ev = JSON.parse(json);
          } catch {
            continue;
          }
          handleEvent(ev);
        }
      }
    } catch (e) {
      setMessages((prev) => [
        ...prev,
        { kind: "error", text: `Connection error: ${(e as Error).message}` },
      ]);
    } finally {
      setLoading(false);
      refreshConversations();
    }
  };

  const handleEvent = (ev: { type: string; [k: string]: unknown }) => {
    switch (ev.type) {
      case "conversation_id":
        setCurrentId(ev.id as string);
        break;
      case "user":
        // already optimistically added
        break;
      case "assistant_text":
        setMessages((prev) => [
          ...prev,
          { kind: "assistant", text: String(ev.content ?? "") },
        ]);
        break;
      case "tool_use":
        setMessages((prev) => [
          ...prev,
          {
            kind: "tool_use",
            name: String(ev.name),
            input: ev.input,
            id: String(ev.id),
          },
        ]);
        break;
      case "tool_result":
        setMessages((prev) => [
          ...prev,
          {
            kind: "tool_result",
            name: String(ev.name ?? ""),
            result: ev.result,
            tool_use_id: String(ev.tool_use_id ?? ""),
          },
        ]);
        break;
      case "error":
        setMessages((prev) => [
          ...prev,
          { kind: "error", text: String(ev.content ?? "unknown error") },
        ]);
        break;
    }
  };

  const onSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    send(input);
  };

  const onKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      send(input);
    }
  };

  return (
    <div className="app">
      <aside className="sidebar">
        <header>
          <h1>AI Agent</h1>
          <button className="new-btn" onClick={startNew}>
            + New
          </button>
        </header>
        <div className="conversations">
          {conversations.map((c) => (
            <div
              key={c.id}
              className={`conversation-item ${c.id === currentId ? "active" : ""}`}
              onClick={() => loadConversation(c.id)}
            >
              {c.title || "New chat"}
            </div>
          ))}
        </div>
        <footer>
          {health ? (
            <>
              <div>Model: {health.model}</div>
              <div>
                API key:{" "}
                <span className={health.openai_key_set ? "ok" : "warn"}>
                  {health.openai_key_set ? "set" : "missing"}
                </span>
              </div>
              <div>
                Google:{" "}
                <span className={health.google.token_present ? "ok" : "warn"}>
                  {health.google.token_present
                    ? "authorized"
                    : health.google.credentials_present
                      ? "needs auth"
                      : "no credentials"}
                </span>
              </div>
            </>
          ) : (
            <div>…</div>
          )}
        </footer>
      </aside>

      <main className="chat">
        <div className="messages" ref={scrollRef}>
          {messages.length === 0 ? (
            <div className="empty">
              <h2>What should we tackle?</h2>
              <div className="hints">
                {HINTS.map((h) => (
                  <button key={h} className="hint" onClick={() => send(h)}>
                    {h}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((m, i) => <MessageView key={i} block={m} />)
          )}
        </div>

        <div className="composer">
          <form onSubmit={onSubmit}>
            <textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={onKeyDown}
              placeholder="Message the agent… (Shift+Enter for newline)"
              disabled={loading}
            />
            <button type="submit" disabled={loading || !input.trim()}>
              {loading ? "…" : "Send"}
            </button>
          </form>
        </div>
      </main>
    </div>
  );
}

function MessageView({ block }: { block: MessageBlock }) {
  switch (block.kind) {
    case "user":
      return (
        <div className="message user">
          <div className="role">you</div>
          <div>{block.text}</div>
        </div>
      );
    case "assistant":
      return (
        <div className="message assistant">
          <div className="role">agent</div>
          <ReactMarkdown>{block.text}</ReactMarkdown>
        </div>
      );
    case "tool_use":
      return (
        <div className="message tool">
          <div className="tool-header">→ {block.name}</div>
          <pre>{JSON.stringify(block.input, null, 2)}</pre>
        </div>
      );
    case "tool_result": {
      const preview =
        typeof block.result === "string"
          ? block.result
          : JSON.stringify(block.result, null, 2);
      const trimmed =
        preview.length > 1500 ? preview.slice(0, 1500) + "\n…[truncated]" : preview;
      return (
        <div className="message tool">
          <div className="tool-header">
            ← {block.name || "tool result"}
          </div>
          <pre>{trimmed}</pre>
        </div>
      );
    }
    case "error":
      return (
        <div className="message" style={{ background: "#3a1d1d", border: "1px solid #5a2d2d" }}>
          <div className="role" style={{ color: "#ff9a9a" }}>error</div>
          <div>{block.text}</div>
        </div>
      );
  }
}
