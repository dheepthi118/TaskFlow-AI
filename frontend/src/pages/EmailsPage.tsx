import { useCallback, useEffect, useState } from "react";
import {
  CheckCircle2, Copy, Mail, Pencil, Plus, Save, Send,
  ShieldAlert, Trash2, Wand2, XCircle,
} from "lucide-react";
import { emailsApi, approvalsApi } from "../services/api";
import type { Approval, EmailDraftItem } from "../types";
import { useToast } from "../context/ToastContext";
import { ApprovalCard } from "../components/ApprovalCard";
import { EmptyState, Spinner } from "../components/ui/Primitives";
import { fmtDateTime } from "../utils/format";

const PURPOSES = [
  { key: "internship", label: "Internship application" },
  { key: "meeting_request", label: "Meeting request" },
  { key: "follow_up", label: "Follow-up" },
  { key: "reply", label: "Reply" },
  { key: "custom", label: "Custom" },
];

const TONES = ["professional", "friendly", "formal"];

/** Visual badge for draft status. */
function StatusBadge({ status }: { status: string }) {
  if (status === "sent") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-primary/15 px-2 py-0.5 text-xs font-semibold text-primary">
        <CheckCircle2 className="h-3 w-3" /> Sent
      </span>
    );
  }
  if (status === "failed") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-destructive/20 px-2 py-0.5 text-xs font-semibold text-foreground">
        <XCircle className="h-3 w-3" /> Failed
      </span>
    );
  }
  if (status === "approved") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-accent px-2 py-0.5 text-xs font-semibold text-foreground">
        Approved
      </span>
    );
  }
  // draft / default
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-muted px-2 py-0.5 text-xs font-semibold text-muted-foreground">
      Draft
    </span>
  );
}

export default function EmailsPage() {
  const { toast } = useToast();
  const [drafts, setDrafts] = useState<EmailDraftItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState<EmailDraftItem | null>(null);
  const [generating, setGenerating] = useState(false);
  const [genPurpose, setGenPurpose] = useState("internship");
  const [genRecipient, setGenRecipient] = useState("");
  const [genPoints, setGenPoints] = useState("");
  const [genTone, setGenTone] = useState("professional");
  const [editing, setEditing] = useState<EmailDraftItem | null>(null);
  const [pendingApprovals, setPendingApprovals] = useState<Approval[]>([]);

  const load = useCallback(() => {
    emailsApi
      .list()
      .then((d) => {
        setDrafts(d);
        // Keep the selected draft in sync with the latest server state
        setSelected((prev) => (prev ? (d.find((x) => x.id === prev.id) ?? d[0] ?? null) : (d[0] ?? null)));
      })
      .catch((e) => toast("error", e.message ?? "Failed to load drafts"))
      .finally(() => setLoading(false));
  }, [toast]);

  const refreshApprovals = useCallback(() => {
    approvalsApi
      .list("pending")
      .then((all) => setPendingApprovals(all.filter((a) => a.action_type === "send_email")))
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    load();
    refreshApprovals();
  }, [load, refreshApprovals]);

  const generate = async (e: React.FormEvent) => {
    e.preventDefault();
    setGenerating(true);
    try {
      const draft = await emailsApi.generate({
        purpose: genPurpose,
        recipient: genRecipient,
        key_points: genPoints,
        tone: genTone,
      });
      toast("success", "Draft generated and saved");
      setSelected(draft);
      load();
    } catch (err) {
      toast("error", err instanceof Error ? err.message : "Generation failed");
    } finally {
      setGenerating(false);
    }
  };

  const saveEdit = async () => {
    if (!editing) return;
    try {
      const updated = await emailsApi.update(editing.id, {
        subject: editing.subject,
        to: editing.to,
        body: editing.body,
        tone: editing.tone,
      });
      toast("success", "Draft saved");
      setEditing(null);
      setSelected(updated);
      load();
    } catch (err) {
      toast("error", err instanceof Error ? err.message : "Save failed");
    }
  };

  const copy = async (draft: EmailDraftItem) => {
    const text = `Subject: ${draft.subject}\nTo: ${draft.to}\n\n${draft.body}`;
    await navigator.clipboard.writeText(text);
    toast("success", "Draft copied to clipboard");
  };

  const requestSend = async (draft: EmailDraftItem) => {
    if (draft.status === "sent") {
      toast("info", "This email has already been sent and cannot be sent again.");
      return;
    }
    if (
      !window.confirm(
        `Request sending "${draft.subject || "(no subject)"}" to ${draft.to || "(no recipient)"}?\n\n` +
          "This creates an approval request. The email is only sent after you explicitly approve it.",
      )
    )
      return;
    try {
      const res = await emailsApi.requestSend(draft.id);
      toast(
        "info",
        res.message ?? "Approval request created. Review it in the approvals panel below.",
      );
      refreshApprovals();
    } catch (err) {
      toast("error", err instanceof Error ? err.message : "Failed to create send request");
    }
  };

  const remove = async (id: number) => {
    if (!window.confirm("Delete this draft?")) return;
    await emailsApi.remove(id).catch(() => undefined);
    if (selected?.id === id) setSelected(null);
    load();
  };

  /** Called by ApprovalCard when the user approves or rejects. */
  const handleApprovalResolved = (resolved: Approval, ok: boolean) => {
    // Remove from local approvals panel
    setPendingApprovals((list) => list.filter((x) => x.id !== resolved.id));
    // Reload drafts so the status badge (Sent / Failed) refreshes
    load();
  };

  const shown = editing ?? selected;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Email Drafts</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          AI-drafted professional emails. Sending always requires your explicit
          approval — Gmail SMTP delivers the message after you approve.
        </p>
      </div>

      <div className="grid gap-4 lg:grid-cols-[380px_1fr]">
        {/* Generator + list */}
        <div className="space-y-4">
          <form onSubmit={generate} className="card space-y-3 p-4">
            <h2 className="flex items-center gap-2 text-sm font-semibold">
              <Wand2 className="h-4 w-4 text-primary" /> Generate a draft
            </h2>
            <select
              className="input"
              value={genPurpose}
              onChange={(e) => setGenPurpose(e.target.value)}
            >
              {PURPOSES.map((p) => (
                <option key={p.key} value={p.key}>
                  {p.label}
                </option>
              ))}
            </select>
            <input
              className="input"
              placeholder="Recipient email address"
              value={genRecipient}
              onChange={(e) => setGenRecipient(e.target.value)}
            />
            <textarea
              className="input min-h-20"
              placeholder="Key points to include…"
              value={genPoints}
              onChange={(e) => setGenPoints(e.target.value)}
            />
            <select
              className="input"
              value={genTone}
              onChange={(e) => setGenTone(e.target.value)}
            >
              {TONES.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
            <button type="submit" className="btn-primary w-full" disabled={generating}>
              {generating ? "Writing…" : "Generate draft"}
            </button>
          </form>

          <div className="card p-4">
            <h3 className="text-sm font-semibold">Saved drafts</h3>
            {loading ? (
              <Spinner />
            ) : drafts.length === 0 ? (
              <p className="py-4 text-xs text-muted-foreground">
                Generated drafts appear here.
              </p>
            ) : (
              <ul className="mt-3 space-y-2">
                {drafts.map((d) => (
                  <li
                    key={d.id}
                    className={`flex cursor-pointer items-start gap-2 rounded-lg border p-2.5 transition-colors ${
                      selected?.id === d.id ? "border-primary/50 bg-primary/5" : "hover:bg-accent"
                    }`}
                    onClick={() => {
                      setSelected(d);
                      setEditing(null);
                    }}
                  >
                    <Mail className="mt-0.5 h-4 w-4 shrink-0 text-primary" />
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium">
                        {d.subject || "(no subject)"}
                      </p>
                      <p className="truncate text-xs text-muted-foreground">
                        to {d.to || "—"} · {d.tone}
                      </p>
                      <div className="mt-1">
                        <StatusBadge status={d.status} />
                      </div>
                    </div>
                    <button
                      className="p-1 text-muted-foreground hover:text-destructive"
                      onClick={(e) => {
                        e.stopPropagation();
                        remove(d.id);
                      }}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>

        {/* Draft viewer + approvals */}
        <div className="space-y-4">
          {!shown ? (
            <EmptyState
              icon={<Mail className="h-7 w-7" />}
              title="No draft selected"
              description="Generate a professional email draft, then review, edit, and request sending. Approval triggers real Gmail delivery."
            />
          ) : (
            <div className="card space-y-4 p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <h2 className="truncate font-semibold">
                      {shown.subject || "(no subject)"}
                    </h2>
                    <StatusBadge status={shown.status} />
                  </div>
                  <p className="text-xs text-muted-foreground">
                    to {shown.to || "—"} · tone: {shown.tone} ·{" "}
                    {fmtDateTime(shown.updated_at)}
                  </p>
                </div>
                <div className="flex gap-2">
                  <button
                    className="btn-secondary"
                    onClick={() => copy(shown)}
                    title="Copy draft"
                  >
                    <Copy className="h-4 w-4" /> Copy
                  </button>
                  {editing ? (
                    <button className="btn-primary" onClick={saveEdit}>
                      <Save className="h-4 w-4" /> Save
                    </button>
                  ) : (
                    <button
                      className="btn-secondary"
                      disabled={shown.status === "sent"}
                      onClick={() => setEditing({ ...shown })}
                      title={shown.status === "sent" ? "Sent emails cannot be edited" : "Edit"}
                    >
                      <Pencil className="h-4 w-4" /> Edit
                    </button>
                  )}
                  <button
                    className="btn-primary"
                    disabled={shown.status === "sent"}
                    onClick={() => requestSend(shown)}
                    title={
                      shown.status === "sent"
                        ? "Already sent"
                        : "Request sending (requires approval)"
                    }
                  >
                    <Send className="h-4 w-4" />
                    {shown.status === "sent" ? "Sent" : "Request send"}
                  </button>
                </div>
              </div>

              {editing ? (
                <div className="space-y-3">
                  <input
                    className="input"
                    value={editing.subject}
                    onChange={(e) =>
                      setEditing({ ...editing, subject: e.target.value })
                    }
                    placeholder="Subject"
                  />
                  <input
                    className="input"
                    value={editing.to}
                    onChange={(e) => setEditing({ ...editing, to: e.target.value })}
                    placeholder="To (email address)"
                  />
                  <select
                    className="input"
                    value={editing.tone}
                    onChange={(e) =>
                      setEditing({ ...editing, tone: e.target.value })
                    }
                  >
                    {TONES.map((t) => (
                      <option key={t} value={t}>
                        {t}
                      </option>
                    ))}
                  </select>
                  <textarea
                    className="input min-h-72 font-mono text-xs"
                    value={editing.body}
                    onChange={(e) => setEditing({ ...editing, body: e.target.value })}
                  />
                </div>
              ) : (
                <pre className="whitespace-pre-wrap rounded-lg bg-muted/40 p-4 font-sans text-sm">
                  {shown.body}
                </pre>
              )}

              {shown.status !== "sent" && (
                <div className="flex items-start gap-2 rounded-lg bg-primary/10 p-3 text-xs text-foreground">
                  <ShieldAlert className="h-4 w-4 shrink-0" />
                  The AI never sends emails automatically. Click <strong>Request send</strong> above,
                  then <strong>Approve</strong> in the panel below to trigger Gmail delivery.
                </div>
              )}

              {shown.status === "sent" && (
                <div className="flex items-start gap-2 rounded-lg bg-primary/10 p-3 text-xs text-foreground">
                  <CheckCircle2 className="h-4 w-4 shrink-0" />
                  This email was delivered to <strong>{shown.to}</strong> via Gmail.
                </div>
              )}

              {shown.status === "failed" && (
                <div className="flex items-start gap-2 rounded-lg bg-destructive/20 p-3 text-xs text-foreground">
                  <XCircle className="h-4 w-4 shrink-0" />
                  Delivery failed. Check your SMTP credentials in <code>backend/.env</code> and
                  try requesting a new send.
                </div>
              )}
            </div>
          )}

          {/* Pending send-approvals inline on this page */}
          {pendingApprovals.length > 0 && (
            <div className="space-y-3">
              <p className="text-sm font-semibold">
                Pending send approvals
                <span className="ml-2 rounded-full bg-primary/15 px-2 text-xs text-primary">
                  {pendingApprovals.length}
                </span>
              </p>
              {pendingApprovals.map((a) => (
                <ApprovalCard
                  key={a.id}
                  approval={a}
                  onResolved={handleApprovalResolved}
                />
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
