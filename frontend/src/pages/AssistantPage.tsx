import { useEffect, useRef, useState } from "react";
import {
  Bot, Cpu, History, Send, Trash2, User as UserIcon, Wrench,
} from "lucide-react";
import { aiApi, approvalsApi } from "../services/api";
import type {
  Approval, ChatResponse, Conversation,
} from "../types";
import { useToast } from "../context/ToastContext";
import { ApprovalCard } from "../components/ApprovalCard";
import { EmptyState, Spinner } from "../components/ui/Primitives";

interface DisplayMessage {
  role: "user" | "assistant" | "tool";
  content: string;
  toolName?: string;
  toolResult?: unknown;
  approval?: Approval | null;
  mode?: string;
  intent?: string;
}

const SUGGESTIONS = [
  "Plan my day",
  "I have three assignments due this week. Organise them.",
  "Schedule two hours for Python practice tomorrow at 4pm",
  "Show my pending tasks",
  "What should I complete first?",
  "Draft an email requesting an internship opportunity",
  "Summarise these meeting notes: …",
];

export default function AssistantPage() {
  const { toast } = useToast();
  const [messages, setMessages] = useState<DisplayMessage[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [conversationId, setConversationId] = useState<number | null>(null);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [showHistory, setShowHistory] = useState(false);
  const [pendingApprovals, setPendingApprovals] = useState<Approval[]>([]);
  const endRef = useRef<HTMLDivElement>(null);

  const refreshApprovals = () => {
    approvalsApi
      .list("pending")
      .then(setPendingApprovals)
      .catch(() => undefined);
  };

  useEffect(refreshApprovals, []);

  useEffect(() => {
    aiApi
      .conversations()
      .then(setConversations)
      .catch(() => undefined);
  }, [messages.length]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, busy]);

  const send = async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || busy) return;
    setBusy(true);
    setInput("");
    setMessages((m) => [...m, { role: "user", content: trimmed }]);
    try {
      const res: ChatResponse = await aiApi.chat(trimmed, conversationId);
      setConversationId(res.conversation_id);
      for (const call of res.tool_calls) {
        setMessages((m) => [
          ...m,
          {
            role: "tool",
            content: `Tool: ${call.tool}`,
            toolName: call.tool,
            toolResult: call.result,
          },
        ]);
      }
      setMessages((m) => [
        ...m,
        {
          role: "assistant",
          content: res.reply,
          mode: res.mode,
          intent: res.intent,
        },
      ]);
      if (res.approval) refreshApprovals();
    } catch (err) {
      toast("error", err instanceof Error ? err.message : "Chat failed");
      setMessages((m) => [
        ...m,
        {
          role: "assistant",
          content:
            "Sorry, something went wrong while processing that request. Please try again.",
        },
      ]);
    } finally {
      setBusy(false);
    }
  };

  const openConversation = async (id: number) => {
    try {
      const msgs = await aiApi.messages(id);
      setConversationId(id);
      setShowHistory(false);
      const display: DisplayMessage[] = [];
      for (const m of msgs) {
        display.push({
          role: m.role === "user" ? "user" : m.role === "assistant" ? "assistant" : "tool",
          content: m.content,
          toolName: m.tool_name ?? undefined,
          toolResult: m.tool_payload,
        });
      }
      setMessages(display);
    } catch {
      toast("error", "Could not load conversation");
    }
  };

  const newConversation = () => {
    setMessages([]);
    setConversationId(null);
  };

  const deleteConversation = async (id: number) => {
    await aiApi.deleteConversation(id).catch(() => undefined);
    if (id === conversationId) newConversation();
    setConversations((cs) => cs.filter((c) => c.id !== id));
  };

  return (
    <div className="flex h-[calc(100vh-7rem)] flex-col gap-4 md:flex-row">
      {/* Conversation history sidebar */}
      <aside
        className={`${showHistory ? "flex" : "hidden"} w-full shrink-0 flex-col md:flex md:w-56`}
      >
        <div className="card flex flex-1 flex-col overflow-hidden p-0">
          <div className="flex items-center justify-between border-b px-4 py-3">
            <p className="text-sm font-semibold">History</p>
            <button
              onClick={() => setShowHistory(false)}
              className="text-muted-foreground md:hidden"
            >
              ✕
            </button>
          </div>
          <div className="flex-1 overflow-y-auto p-2">
            {conversations.length === 0 ? (
              <p className="px-2 py-4 text-xs text-muted-foreground">
                No conversations yet.
              </p>
            ) : (
              conversations.map((c) => (
                <div
                  key={c.id}
                  className={`group flex items-center gap-1 rounded-lg px-2 py-1.5 text-xs ${
                    c.id === conversationId
                      ? "bg-primary/10 text-primary"
                      : "hover:bg-accent"
                  }`}
                >
                  <button
                    className="flex-1 truncate text-left"
                    onClick={() => openConversation(c.id)}
                    title={c.title}
                  >
                    {c.title || `Conversation #${c.id}`}
                  </button>
                  <button
                    className="opacity-0 transition-opacity group-hover:opacity-100"
                    onClick={() => deleteConversation(c.id)}
                    title="Delete"
                  >
                    <Trash2 className="h-3.5 w-3.5 text-muted-foreground hover:text-destructive" />
                  </button>
                </div>
              ))
            )}
          </div>
          <button className="btn-secondary m-2" onClick={newConversation}>
            New conversation
          </button>
        </div>
      </aside>

      {/* Chat area */}
      <div className="card flex min-w-0 flex-1 flex-col overflow-hidden p-0">
        <div className="flex items-center gap-3 border-b px-4 py-3">
          <div className="rounded-lg bg-primary p-2 text-primary-foreground">
            <Bot className="h-5 w-5" />
          </div>
          <div className="min-w-0">
            <p className="text-sm font-semibold">AI Assistant</p>
            <p className="text-xs text-muted-foreground">
              Natural language · tool calling · human approval
            </p>
          </div>
          <button
            className="btn-secondary ml-auto md:hidden"
            onClick={() => setShowHistory(true)}
          >
            <History className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto p-4">
          {messages.length === 0 && (
            <div className="flex h-full flex-col items-center justify-center gap-4">
              <EmptyState
                icon={<Bot className="h-7 w-7" />}
                title="How can I help you today?"
                description="Ask me to plan your day, create tasks, schedule study sessions, draft emails, or summarise notes."
              />
              <div className="flex flex-wrap justify-center gap-2">
                {SUGGESTIONS.map((s) => (
                  <button
                    key={s}
                    className="badge bg-accent px-3 py-1.5 text-accent-foreground transition-colors hover:bg-primary/10"
                    onClick={() => send(s)}
                  >
                    {s}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((m, i) => (
            <div key={i}>
              {m.role === "user" ? (
                <div className="flex justify-end">
                  <div className="flex max-w-[80%] items-start gap-2.5">
                    <div className="rounded-xl rounded-tr-sm bg-primary px-4 py-2.5 text-sm text-primary-foreground shadow-soft">
                      {m.content}
                    </div>
                    <div className="rounded-full bg-accent p-2 text-muted-foreground">
                      <UserIcon className="h-4 w-4" />
                    </div>
                  </div>
                </div>
              ) : m.role === "tool" ? (
                <details className="rounded-lg border bg-muted/40 px-3 py-2 text-xs">
                  <summary className="flex cursor-pointer items-center gap-2 font-medium text-muted-foreground">
                    <Wrench className="h-3.5 w-3.5" />
                    {m.toolName} executed
                  </summary>
                  <pre className="mt-2 max-h-48 overflow-auto whitespace-pre-wrap break-all text-muted-foreground">
                    {JSON.stringify(m.toolResult, null, 2)}
                  </pre>
                </details>
              ) : (
                <div className="flex justify-start">
                  <div className="flex max-w-[85%] items-start gap-2.5">
                    <div className="rounded-full bg-primary/15 p-2 text-primary">
                      <Bot className="h-4 w-4" />
                    </div>
                    <div>
                      <div className="rounded-xl rounded-tl-sm bg-card px-4 py-2.5 text-sm shadow-soft border">
                        {m.content.split("\n").map((line, j) => (
                          <p
                            key={j}
                            className={
                              line.startsWith("http") ||
                              line.startsWith("##") ||
                              line.startsWith("[") ||
                              line.startsWith("(")
                                ? "mb-1 text-xs"
                                : "mb-1"
                            }
                            style={{ whiteSpace: "pre-wrap" }}
                          >
                            {line}
                          </p>
                        ))}
                      </div>
                      {(m.mode === "mock" || m.intent) && (
                        <p className="mt-1 flex items-center gap-1 pl-1 text-[11px] text-muted-foreground">
                          <Cpu className="h-3 w-3" />
                          intent: {m.intent || "—"} · mode: {m.mode || "mock"}
                        </p>
                      )}
                    </div>
                  </div>
                </div>
              )}
            </div>
          ))}

          {busy && (
            <div className="flex items-center gap-2 text-sm text-muted-foreground">
              <div className="rounded-full bg-primary/15 p-2 text-primary">
                <Bot className="h-4 w-4" />
              </div>
              The agent is thinking and calling tools…
            </div>
          )}
          <div ref={endRef} />
        </div>

        <form
          className="flex gap-2 border-t p-3"
          onSubmit={(e) => {
            e.preventDefault();
            send(input);
          }}
        >
          <input
            className="input"
            placeholder="e.g. Plan my day, or: Remind me about my project tomorrow"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            disabled={busy}
          />
          <button type="submit" className="btn-primary shrink-0" disabled={busy || !input.trim()}>
            <Send className="h-4 w-4" />
          </button>
        </form>
      </div>

      {/* Pending approvals panel */}
      <aside className="w-full shrink-0 space-y-3 overflow-y-auto md:w-72">
        <p className="text-sm font-semibold">
          Pending approvals
          {pendingApprovals.length > 0 && (
            <span className="ml-2 rounded-full bg-primary/15 px-2 text-xs text-primary">
              {pendingApprovals.length}
            </span>
          )}
        </p>
        {pendingApprovals.length === 0 ? (
          <p className="card p-4 text-xs text-muted-foreground">
            No actions awaiting approval. The agent will show proposed calendar
            changes, deletions and email sends here.
          </p>
        ) : (
          pendingApprovals.map((a) => (
            <ApprovalCard
              key={a.id}
              approval={a}
              onResolved={(resolved) => {
                setPendingApprovals((list) =>
                  list.filter((x) => x.id !== resolved.id),
                );
                setMessages((m) => [
                  ...m,
                  {
                    role: "assistant",
                    content: `✅ Approval "${resolved.description}" resolved. The action has been applied or discarded according to your choice.`,
                  },
                ]);
              }}
            />
          ))
        )}
      </aside>
    </div>
  );
}
