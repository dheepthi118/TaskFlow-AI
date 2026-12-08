const API_BASE_URL = (import.meta.env?.VITE_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

export async function request(path, options = {}) {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const url = `${API_BASE_URL}${normalizedPath}`;
  const headers = {
    "Content-Type": "application/json",
    ...(options.headers || {}),
  };

  const response = await fetch(url, {
    ...options,
    headers,
  });

  const isJson = response.headers.get("content-type")?.includes("application/json");
  const payload = isJson ? await response.json() : await response.text();

  if (!response.ok) {
    const message =
      (payload && typeof payload === "object" && (payload.detail || payload.message)) ||
      (typeof payload === "string" && payload) ||
      `Request failed with status ${response.status}`;
    const error = new Error(message);
    error.status = response.status;
    error.payload = payload;
    throw error;
  }

  return payload;
}

// Notes endpoints
export function listNotes({ tag, q } = {}) {
  const params = new URLSearchParams();
  if (tag) params.set("tag", tag);
  if (q) params.set("q", q);
  const query = params.toString();
  return request(`/api/notes${query ? `?${query}` : ""}`);
}

export function createNote(payload) {
  return request("/api/notes", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateNote(noteId, payload) {
  return request(`/api/notes/${noteId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function deleteNote(noteId) {
  return request(`/api/notes/${noteId}`, {
    method: "DELETE",
  });
}

export function summarizeNote(noteId, payload = { max_bullet_points: 5, extract_action_items: true }) {
  return request(`/api/notes/${noteId}/summarize`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

// Email draft & HITL approval endpoints
export function generateEmailDraft(payload) {
  return request("/api/emails/drafts/generate", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listEmailDrafts(status) {
  const query = status ? `?status=${encodeURIComponent(status)}` : "";
  return request(`/api/emails/drafts${query}`);
}

export function updateEmailDraft(draftId, payload) {
  return request(`/api/emails/drafts/${draftId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function requestEmailApproval(draftId) {
  return request(`/api/emails/drafts/${draftId}/request-approval`, {
    method: "POST",
  });
}

export function approveEmailDraft(draftId) {
  return request(`/api/emails/drafts/${draftId}/approve`, {
    method: "POST",
  });
}

export function rejectEmailDraft(draftId) {
  return request(`/api/emails/drafts/${draftId}/reject`, {
    method: "POST",
  });
}

export function sendEmailDraft(draftId, { mock } = {}) {
  const query = typeof mock === "boolean" ? `?mock=${mock}` : "";
  return request(`/api/emails/drafts/${draftId}/send${query}`, {
    method: "POST",
  });
}
