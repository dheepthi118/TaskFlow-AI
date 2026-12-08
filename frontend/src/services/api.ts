const API_BASE = import.meta.env.VITE_API_BASE ?? "/api";

function token(): string | null {
  return localStorage.getItem("token");
}

function clearExpiredSession() {
  localStorage.removeItem("token");
  localStorage.removeItem("user");
  window.dispatchEvent(new Event("auth:expired"));
}

async function errorMessage(resp: Response): Promise<string> {
  let detail = `${resp.status} ${resp.statusText}`;
  try {
    const body = await resp.json();
    if (typeof body?.detail === "string") detail = body.detail;
    else if (body?.detail) detail = JSON.stringify(body.detail);
    else if (body?.message) detail = body.message;
  } catch {
    /* non-JSON error */
  }
  return detail;
}

async function fetchResponse(path: string, options: RequestInit = {}): Promise<Response> {
  const isMultipart =
    typeof FormData !== "undefined" && options.body instanceof FormData;
  const headers: Record<string, string> = {
    ...((options.headers as Record<string, string>) || {}),
  };
  if (!isMultipart && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  if (token()) headers["Authorization"] = `Bearer ${token()}`;

  const resp = await fetch(`${API_BASE}${path}`, { ...options, headers });

  if (resp.status === 401) clearExpiredSession();
  if (!resp.ok) throw new Error(await errorMessage(resp));
  return resp;
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const resp = await fetchResponse(path, options);
  if (resp.status === 204) return undefined as T;
  return resp.json();
}

function upload<T>(
  path: string,
  body: FormData,
  onProgress?: (progress: number) => void,
): Promise<T> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_BASE}${path}`);
    const authToken = token();
    if (authToken) xhr.setRequestHeader("Authorization", `Bearer ${authToken}`);
    xhr.upload.addEventListener("progress", (event) => {
      if (event.lengthComputable && event.total > 0) {
        onProgress?.(event.loaded / event.total);
      }
    });
    xhr.addEventListener("load", () => {
      if (xhr.status === 401) clearExpiredSession();
      if (xhr.status < 200 || xhr.status >= 300) {
        let detail = `${xhr.status} ${xhr.statusText}`;
        try {
          const body = JSON.parse(xhr.responseText);
          if (typeof body?.detail === "string") detail = body.detail;
          else if (body?.detail) detail = JSON.stringify(body.detail);
          else if (body?.message) detail = body.message;
        } catch {
          /* non-JSON error */
        }
        reject(new Error(detail));
        return;
      }
      try {
        resolve(JSON.parse(xhr.responseText) as T);
      } catch {
        reject(new Error("The server returned an invalid response for the PDF upload."));
      }
    });
    xhr.addEventListener("error", () => reject(new Error("The PDF upload failed due to a network error.")));
    xhr.addEventListener("abort", () => reject(new Error("The PDF upload was cancelled.")));
    xhr.send(body);
  });
}

export const api = {
  get: <T>(path: string) => request<T>(path),
  getBlob: (path: string) => fetchResponse(path).then((resp) => resp.blob()),
  post: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "POST", body: body ? JSON.stringify(body) : undefined }),
  postForm: <T>(path: string, body: FormData, onProgress?: (progress: number) => void) =>
    upload<T>(path, body, onProgress),
  put: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "PUT", body: body ? JSON.stringify(body) : undefined }),
  delete: <T>(path: string) => request<T>(path, { method: "DELETE" }),
};

// ---------------------------------------------------------------- auth
export const authApi = {
  register: (email: string, password: string, fullName: string) =>
    api.post<{ access_token: string }>("/auth/register", {
      email, password, full_name: fullName,
    }),
  login: (email: string, password: string) =>
    api.post<{ access_token: string }>("/auth/login", { email, password }),
  me: () => api.get<import("../types").User>("/auth/me"),
  updateMe: (data: { full_name?: string; password?: string }) =>
    api.put<import("../types").User>("/auth/me", data),
};

// ---------------------------------------------------------------- tasks
export const tasksApi = {
  list: (params: Record<string, string | number | boolean> = {}) => {
    const q = new URLSearchParams(
      Object.entries(params).map(([k, v]) => [k, String(v)]),
    );
    return api.get<import("../types").Task[]>(`/tasks?${q}`);
  },
  get: (id: number) => api.get<import("../types").Task>(`/tasks/${id}`),
  create: (data: import("../types").TaskInput) =>
    api.post<import("../types").Task>("/tasks", data),
  update: (id: number, data: Partial<import("../types").TaskInput>) =>
    api.put<import("../types").Task>(`/tasks/${id}`, data),
  remove: (id: number) => api.delete<void>(`/tasks/${id}`),
  next: () => api.get<import("../types").Task | null>("/tasks/next"),
};

// ---------------------------------------------------------------- planner
export const plannerApi = {
  generate: (date?: string) =>
    api.post<import("../types").DailyPlan>(`/planner/generate${date ? `?date=${date}` : ""}`),
  today: () => api.get<import("../types").DailyPlan>("/planner/today"),
};

// ---------------------------------------------------------------- calendar
export const calendarApi = {
  events: (start?: string, end?: string) => {
    const q = new URLSearchParams();
    if (start) q.set("start", start);
    if (end) q.set("end", end);
    return api.get<import("../types").CalendarEventItem[]>(`/calendar/events?${q}`);
  },
  create: (data: Omit<import("../types").CalendarEventItem, "id" | "created_at" | "updated_at">) =>
    api.post<{ event: import("../types").CalendarEventItem | null; conflicts: import("../types").EventConflict[]; message: string }>(
      "/calendar/events", data,
    ),
  update: (id: number, data: Record<string, unknown>) =>
    api.put<import("../types").CalendarEventItem>(`/calendar/events/${id}`, data),
  remove: (id: number) => api.delete<void>(`/calendar/events/${id}`),
  conflicts: (start: string, end: string) =>
    api.get<import("../types").EventConflict[]>(
      `/calendar/conflicts?start=${encodeURIComponent(start)}&end=${encodeURIComponent(end)}`),
};

// ---------------------------------------------------------------- ai
export const aiApi = {
  chat: (message: string, conversationId: number | null) =>
    api.post<import("../types").ChatResponse>("/ai/chat", {
      message, conversation_id: conversationId,
    }),
  conversations: () => api.get<import("../types").Conversation[]>("/ai/conversations"),
  messages: (id: number) =>
    api.get<import("../types").ChatMessage[]>(`/ai/conversations/${id}`),
  deleteConversation: (id: number) => api.delete<void>(`/ai/conversations/${id}`),
};

// ---------------------------------------------------------------- emails
export const emailsApi = {
  list: () => api.get<import("../types").EmailDraftItem[]>("/emails"),
  generate: (data: { purpose: string; recipient?: string; key_points?: string; tone?: string; context?: string }) =>
    api.post<import("../types").EmailDraftItem>("/emails/draft", data),
  create: (data: { subject: string; to: string; body: string; tone: string }) =>
    api.post<import("../types").EmailDraftItem>("/emails", data),
  update: (id: number, data: Record<string, unknown>) =>
    api.put<import("../types").EmailDraftItem>(`/emails/${id}`, data),
  remove: (id: number) => api.delete<void>(`/emails/${id}`),
  requestSend: (id: number) =>
    api.post<{ pending_approval_id: number; message: string }>(`/emails/${id}/send`),
};

// ---------------------------------------------------------------- notes
export const notesApi = {
  list: () => api.get<import("../types").NoteItem[]>("/notes"),
  create: (data: { title: string; content: string }) =>
    api.post<import("../types").NoteItem>("/notes", data),
  update: (id: number, data: { title?: string; content?: string }) =>
    api.put<import("../types").NoteItem>(`/notes/${id}`, data),
  remove: (id: number) => api.delete<void>(`/notes/${id}`),
  uploadPdf: (file: File, onProgress?: (progress: number) => void) => {
    const formData = new FormData();
    formData.append("file", file);
    return api.postForm<import("../types").NoteItem>("/notes/pdf", formData, onProgress);
  },
  summarisePdf: (id: number) =>
    api.post<import("../types").NoteItem>(`/notes/${id}/summarise-pdf`),
  askAboutPdf: (id: number, question: string) =>
    api.post<import("../types").DocumentAnswer>(`/notes/${id}/ask`, { question }),
  pdf: (id: number) => api.getBlob(`/notes/${id}/pdf`),
  summarise: (data: { note_id?: number; text?: string }) =>
    api.post<import("../types").SummaryResult>("/notes/summarise", data),
  actionItems: (data: { note_id?: number; text?: string; create_tasks?: boolean }) =>
    api.post<{ action_items: string[]; created_task_ids: number[] }>(
      "/notes/action-items", data),
};

// ---------------------------------------------------------------- reminders
export const remindersApi = {
  list: (params: { upcoming?: boolean; due?: boolean } = {}) => {
    const q = new URLSearchParams();
    if (params.upcoming) q.set("upcoming", "true");
    if (params.due) q.set("due", "true");
    return api.get<import("../types").ReminderItem[]>(`/reminders?${q}`);
  },
  create: (data: { title: string; message?: string; kind?: string; remind_at: string }) =>
    api.post<import("../types").ReminderItem>("/reminders", data),
  remove: (id: number) => api.delete<void>(`/reminders/${id}`),
};

// ---------------------------------------------------------------- approvals
export const approvalsApi = {
  list: (status = "pending") =>
    api.get<import("../types").Approval[]>(`/approvals?status=${status}`),
  approve: (id: number, editedPayload?: Record<string, unknown>) =>
    api.post<{ ok: boolean; result: Record<string, unknown> }>(
      `/approvals/${id}/approve`, { edited_payload: editedPayload ?? null }),
  reject: (id: number) =>
    api.post<{ ok: boolean; message: string }>(`/approvals/${id}/reject`, {}),
};

// ---------------------------------------------------------------- preferences & memory
export const prefsApi = {
  get: () => api.get<import("../types").Preferences>("/preferences"),
  update: (data: import("../types").Preferences) =>
    api.put<import("../types").Preferences>("/preferences", data),
};

export const memoryApi = {
  list: () => api.get<{ id: number; kind: string; content: string; created_at: string }[]>("/memory"),
  add: (content: string, kind = "fact") => api.post<{ ok: boolean }>("/memory", { content, kind }),
  remove: (id: number) => api.delete<void>(`/memory/${id}`),
};

// ---------------------------------------------------------------- dashboard
export const dashboardApi = {
  get: () => api.get<import("../types").DashboardData>("/dashboard"),
  analytics: () => api.get<import("../types").AnalyticsData>("/analytics"),
  activities: () =>
    api.get<{ id: number; action: string; actor: string; detail: string | null; at: string }[]>(
      "/activities"),
};
