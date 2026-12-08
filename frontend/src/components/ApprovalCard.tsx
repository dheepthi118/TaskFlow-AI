import { useState } from "react";
import { Check, Mail, Pencil, ShieldAlert, X } from "lucide-react";
import { approvalsApi } from "../services/api";
import type { Approval } from "../types";
import { useToast } from "../context/ToastContext";
import { fmtDateTime } from "../utils/format";

const HIDE_KEYS = new Set(["reason"]);

/** Extract the most useful human-readable string from an approval result. */
function extractMessage(result: Record<string, unknown> | null | undefined): string {
  if (!result) return "";
  if (typeof result.message === "string" && result.message) return result.message;
  if (typeof result.error === "string" && result.error) return result.error;
  return "";
}

export function ApprovalCard({
  approval,
  onResolved,
}: {
  approval: Approval;
  onResolved: (approval: Approval, ok: boolean, message: string) => void;
}) {
  const { toast } = useToast();
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState(false);
  const [edited, setEdited] = useState<Record<string, unknown>>(approval.payload);

  const pretty = (key: string) => key.replace(/_/g, " ");
  const isSendEmail = approval.action_type === "send_email";

  const act = async (approve: boolean) => {
    setBusy(true);
    try {
      if (approve) {
        const res = await approvalsApi.approve(
          approval.id,
          editing ? edited : undefined,
        );
        const ok = res.ok ?? false;
        const msg = extractMessage(res.result);

        if (isSendEmail) {
          if (ok) {
            toast("success", msg || "Email sent successfully.");
          } else {
            // Surface the real failure reason — never claim success
            toast("error", msg || "Email delivery failed. Check your SMTP configuration.");
          }
        } else {
          toast(
            ok ? "success" : "error",
            ok ? "Action executed after your approval." : (msg || "Execution failed."),
          );
        }

        onResolved(approval, ok, msg);
      } else {
        await approvalsApi.reject(approval.id);
        toast("info", "Action rejected. Nothing was executed.");
        onResolved(approval, false, "Rejected by user");
      }
    } catch (err) {
      toast("error", err instanceof Error ? err.message : "Approval request failed");
    } finally {
      setBusy(false);
    }
  };

  const payload = (editing ? edited : approval.payload) ?? {};

  return (
    <div className="card border-primary/30 p-4">
      <div className="flex items-start gap-3">
        <div className={`rounded-lg p-2 ${
          isSendEmail
            ? "bg-primary/15 text-primary"
            : "bg-destructive/20 text-foreground"
        }`}>
          {isSendEmail
            ? <Mail className="h-5 w-5" />
            : <ShieldAlert className="h-5 w-5" />}
        </div>
        <div className="min-w-0 flex-1">
          <p className="text-sm font-semibold">
            Approval required: {approval.description}
          </p>
          <p className="mt-0.5 text-xs text-muted-foreground">
            Tool: {approval.tool_name} · created {fmtDateTime(approval.created_at)}
          </p>

          <div className="mt-3 rounded-lg bg-muted/60 p-3">
            <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
              Proposed change
            </p>
            <dl className="space-y-1 text-sm">
              {Object.entries(payload)
                .filter(([k]) => !HIDE_KEYS.has(k))
                .map(([key, value]) => (
                  <div key={key} className="flex gap-2">
                    <dt className="min-w-24 text-muted-foreground">
                      {pretty(key)}:
                    </dt>
                    <dd className="break-all font-medium">
                      {String(value ?? "—")}
                    </dd>
                  </div>
                ))}
            </dl>
          </div>

          {isSendEmail && (
            <p className="mt-2 rounded-lg bg-primary/10 px-3 py-2 text-xs text-foreground">
              Clicking <strong>Approve</strong> will transmit this email via Gmail.
              This action cannot be undone.
            </p>
          )}

          <div className="mt-3 flex flex-wrap gap-2">
            <button
              className="btn-primary"
              disabled={busy}
              onClick={() => act(true)}
            >
              <Check className="h-4 w-4" />
              {busy && isSendEmail ? "Sending…" : busy ? "Executing…" : "Approve"}
            </button>
            <button
              className="btn-outline"
              disabled={busy}
              onClick={() => act(false)}
            >
              <X className="h-4 w-4" /> Reject
            </button>
            <button
              className="btn-secondary"
              onClick={() => setEditing((e) => !e)}
            >
              <Pencil className="h-4 w-4" /> Edit
            </button>
          </div>

          {editing && (
            <div className="mt-3 space-y-2">
              {Object.entries(payload).map(([key, value]) => (
                <label key={key} className="block text-xs">
                  <span className="text-muted-foreground">{pretty(key)}</span>
                  <input
                    className="input mt-1"
                    value={String(value ?? "")}
                    onChange={(e) =>
                      setEdited({ ...edited, [key]: e.target.value })
                    }
                  />
                </label>
              ))}
              <p className="text-xs text-muted-foreground">
                Edited values are used when you approve.
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
