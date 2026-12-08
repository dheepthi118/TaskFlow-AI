# TaskFlow AI — Architecture

## 1. Overview

TaskFlow AI is an agentic personal productivity application: a FastAPI backend
exposes a REST API and hosts a LangGraph tool-using agent; a React frontend
consumes the API and renders chat, planner, calendar, tasks, emails, notes,
reminders, analytics and settings.

## 2. High-level diagram

```
┌──────────────────────────────────────────────────────────────────┐
│ React + Vite frontend (http://localhost:5173)                     │
│  Pages: Dashboard · Assistant · Tasks · Planner · Calendar ·      │
│         Emails · Notes · Reminders · Analytics · Settings        │
│  Contexts: Auth (JWT) · Theme · Toasts                           │
└──────────────────────────┬───────────────────────────────────────┘
                           │ REST / JSON, Bearer JWT
┌──────────────────────────▼───────────────────────────────────────┐
│ FastAPI backend (http://localhost:8000)                           │
│  Routers: auth · tasks · planner · calendar · ai · emails ·       │
│           notes · reminders · approvals · preferences ·           │
│           memory · dashboard · analytics · activities            │
│  Middleware: CORS · JWT dependency (get_current_user)            │
├──────────────────────────────────────────────────────────────────┤
│ LangGraph agent workflow                                          │
│  intent → plan → execute → validate →(retry)→ respond             │
│  LLM providers: mock | openai | gemini  (httpx)                  │
│  Short-term memory: conversation messages (window 12)            │
│  Long-term memory: preference learning + fact store              │
├──────────────────────────────────────────────────────────────────┤
│ Tool registry (18 tools, JSON-schema validated args)             │
│  create_task · update_task · delete_task* · get_tasks ·           │
│  search_tasks · generate_daily_plan · get_calendar_events ·      │
│  create_calendar_event* · update_calendar_event* ·                │
│  delete_calendar_event* · detect_schedule_conflicts ·             │
│  create_email_draft · get_email_drafts · summarise_notes ·       │
│  extract_action_items · create_reminder · get_user_preferences · │
│  update_user_preferences        (* require human approval)       │
├──────────────────────────────────────────────────────────────────┤
│ Services: tasks · planner · calendar · email · notes · reminders │
│           approvals (execution) · long/short-term memory         │
├──────────────────────────────────────────────────────────────────┤
│ SQLAlchemy ORM → SQLite (dev) / PostgreSQL (deploy)               │
│ APScheduler: reminder delivery loop                               │
└──────────────────────────────────────────────────────────────────┘
```

## 3. Agentic workflow (LangGraph)

```
User input
   │
   ▼
[Intent Detection]  rule-based NLU (mock) or LLM function calling
   │                 extracts: intent, dates, durations, priority, title
   ▼
[Context Retrieval] conversation history + long-term memories + preferences
   ▼
[Planning]          choose tools + arguments
   │                (deterministic plan in mock mode; LLM-selected otherwise)
   ▼
[Tool Execution]    tools run against the DB with per-user scoping
   │                consequential tools create PendingApproval rows
   ▼
[Validation]        failure? → one retry pass → else continue
   ▼
[Approval Check]    if any result requires approval → the pending action is
   │                returned to the UI; execution waits for the user
   ▼
[Response]          structured reply + tool-call records + approval reference
```

State is a TypedDict (`AgentState`). The graph is compiled per request with
db/user/llm bound into node closures; if `langgraph` is not installed, a
sequential fallback executes the same nodes in order.

## 4. Human-in-the-loop approval

Consequential actions never execute directly:

1. The tool writes a `PendingApproval` row (action_type, payload, description).
2. The chat response surfaces the approval; the Assistant page shows the card.
3. The user sees exactly what will change and can edit values inline.
4. `POST /api/approvals/{id}/approve` executes through `approval_service.execute`,
   which re-validates (including conflict detection at execution time).
5. `POST /api/approvals/{id}/reject` discards the action. Nothing is executed.

Approval-gated actions: create/update/delete calendar event, delete task,
send email.

## 5. Memory

- **Short-term**: the last N conversation messages, re-sent as chat history
  each turn; also cross-conversation recent instructions.
- **Long-term**: `UserPreference` (working hours, break length, meeting
  length, focus limits, weekend study) + `AgentMemory` (facts). Preferences are
  learned automatically from statements ("I work 9 to 6") via regex patterns,
  and can be edited/deleted in Settings.

## 6. Database schema (14 tables)

| Table | Purpose | Key relations |
|-------|---------|---------------|
| users | accounts | 1-to-many to all user data |
| tasks | productivity items | user_id FK, subtasks |
| subtasks | task breakdown | task_id FK |
| calendar_events | schedule | user_id FK, indexed (user, start) |
| email_drafts | saved drafts | user_id FK |
| notes | note content | user_id FK |
| note_documents | original PDF, extracted text, file metadata, structured summary | 1-to-1 with note |
| reminders | scheduled pings | user_id FK, indexed (user, time) |
| user_preferences | scheduling prefs | 1-to-1 with user |
| conversations | chat threads | user_id FK |
| conversation_messages | short-term memory | conversation_id FK |
| agent_memories | long-term facts | user_id FK |
| pending_approvals | HITL queue | user_id FK |
| activity_logs | audit trail | user_id FK |

All user-owned rows cascade on user deletion. Timestamps are UTC.

## 7. Security model

- bcrypt password hashing, PyJWT access tokens (24h default).
- Every protected endpoint resolves the current user from the token; all
  queries filter by `user_id`, so cross-user access is impossible by
  construction (verified by test 16).
- The LLM cannot execute SQL or code; it can only call registered tools with
  schema-validated arguments.
- Frontend never sees API keys; all LLM calls happen server-side.
- CORS restricted to the frontend dev origins.

## 8. Deployment notes

- Swap `DATABASE_URL` to PostgreSQL (SQLAlchemy dialect change only).
- `source` field on calendar events is reserved for a Google Calendar sandbox
  integration (mock events ship with `source="mock"`).
- Email sending is intentionally not wired to any provider; approval of a
  send only records intent (mock provider).
