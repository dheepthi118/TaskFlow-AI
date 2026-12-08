import React, { useEffect, useState } from "react";
import {
  approveEmailDraft,
  listEmailDrafts,
  rejectEmailDraft,
  sendEmailDraft,
} from "../services/api";

export default function ApprovalDialog() {
  const [drafts, setDrafts] = useState([]);
  const [busyId, setBusyId] = useState(null);
  const [statusMessage, setStatusMessage] = useState("");
  const [error, setError] = useState("");

  async function loadDrafts() {
    try {
      setError("");
      const data = await listEmailDrafts();
      setDrafts(Array.isArray(data) ? data : []);
    } catch (err) {
      setError(err.message || "Failed to load email drafts");
    }
  }

  useEffect(() => {
    loadDrafts();
  }, []);

  async function handleApprove(draftId) {
    try {
      setBusyId(draftId);
      setError("");
      setStatusMessage("");
      await approveEmailDraft(draftId);
      setStatusMessage("Draft approved. Ready to send.");
      await loadDrafts();
    } catch (err) {
      setError(err.message || "Failed to approve draft");
    } finally {
      setBusyId(null);
    }
  }

  async function handleReject(draftId) {
    try {
      setBusyId(draftId);
      setError("");
      setStatusMessage("");
      await rejectEmailDraft(draftId);
      setStatusMessage("Draft rejected.");
      await loadDrafts();
    } catch (err) {
      setError(err.message || "Failed to reject draft");
    } finally {
      setBusyId(null);
    }
  }

  async function handleSend(draftId, mock = true) {
    try {
      setBusyId(draftId);
      setError("");
      setStatusMessage("");
      const result = await sendEmailDraft(draftId, { mock });
      setStatusMessage(result.detail || `Status: ${result.status}`);
      await loadDrafts();
    } catch (err) {
      setError(err.message || "Failed to send draft");
    } finally {
      setBusyId(null);
    }
  }

  return (
    <section aria-label="Approval request">
      <h2>Email Draft Approvals</h2>
      {statusMessage && <p role="status">{statusMessage}</p>}
      {error && <p role="alert">{error}</p>}

      {drafts.length === 0 ? (
        <p>No email drafts found.</p>
      ) : (
        <ul>
          {drafts.map((draft) => (
            <li key={draft.id}>
              <strong>{draft.subject}</strong> — <span>Status: {draft.status}</span>
              <p>To: {Array.isArray(draft.to) ? draft.to.join(", ") : draft.to}</p>
              <p>{draft.body}</p>
              {draft.status !== "sent" && (
                <div>
                  <button
                    type="button"
                    disabled={busyId === draft.id}
                    onClick={() => handleApprove(draft.id)}
                  >
                    Approve
                  </button>
                  <button
                    type="button"
                    disabled={busyId === draft.id}
                    onClick={() => handleReject(draft.id)}
                  >
                    Reject
                  </button>
                  <button
                    type="button"
                    disabled={busyId === draft.id || draft.status !== "approved"}
                    onClick={() => handleSend(draft.id, true)}
                  >
                    Send (Mock)
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
