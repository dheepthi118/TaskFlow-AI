# Responsible AI, Security & Limitations

## 1. Guiding principles

1. **Human-in-the-loop**: the agent proposes, the user disposes. No
   consequential action executes without explicit approval.
2. **Least privilege**: the LLM can only call 18 registered tools with
   schema-validated arguments. It can never run SQL, code, or filesystem
   operations.
3. **Data minimisation**: only productivity-relevant preferences and
   user-supplied text are stored. Sensitive personal, financial, or medical
   data is never requested and should not be entered.
4. **Transparency**: mock-mode responses are labelled; extracted vs
   AI-generated information is visually distinguished in the Notes module.

## 2. Approval-gated actions

| Action | Behaviour |
|--------|-----------|
| Create calendar event | PendingApproval created; conflict-checked at approval time |
| Update calendar event | Same |
| Delete calendar event | Same |
| Delete task | Same |
| Send email | Same; no email provider exists (mock) so nothing is transmitted |

Reads and non-consequential writes (create task, create reminder, save draft,
summarise, preferences) run directly.

## 3. Security measures

- **Auth**: bcrypt (cost 12 default) password hashing; JWT HS256 tokens with
  expiry; bearer-scheme dependency on every protected route.
- **Isolation**: every query filters on `user_id` taken from the token. Test 16
  verifies a second user cannot read another's tasks (404).
- **Input validation**: Pydantic models at every boundary (length limits,
  enums, types). Invalid datetimes, negative durations, and oversized strings
  are rejected with 422.
- **Injection safety**: SQLAlchemy parameter binding everywhere; search uses
  bound `ILIKE` patterns. No raw SQL.
- **Secrets**: only in environment variables; the frontend has no key access.
  LLM calls are server-side only.
- **CORS**: restricted to the configured frontend origins.
- **Audit**: `activity_logs` records user, agent and system actions.
- **LLM containment**: tool failures return structured errors (never
  exceptions to the client); the agent retries once and then reports failure.
  `httpx` calls have 60s timeouts and retry with exponential logging.

## 4. Mock mode

Without `LLM_API_KEY`, the app runs a deterministic rule-based agent
(intent regexes, date/duration/priority extraction, template-based email and
extractive summarisation). This guarantees the core application is fully
functional with no paid third-party API, and responses are reproducible for
testing. All mock interactions are labelled "Mock mode" in the UI.

## 5. Known limitations & hallucination risks

- **Mock NLU**: regex-based intent detection can misread compound or
  heavily abbreviated instructions ("plan my day and also draft the email")
  — only the first intent is acted on. With a real LLM this improves.
- **Date parsing**: natural-language dates are best-effort; ambiguous cases
  ("next week") are resolved to +7 days. Missing dates are never invented
  (test 6).
- **Summarisation**: extractive (sentence ranking). It cannot paraphrase or
  genuinely reframe; it may occasionally select a noisy sentence as a
  "key point".
- **Planner**: greedy packing by priority/deadline. It cannot move existing
  events, and if the day is full, tasks remain unscheduled (reported, not
  hidden).
- **Emails**: template-generated in mock mode. A real LLM produces richer
  drafts. Sending is intentionally impossible — approving a send only
  records the intent (no SMTP provider is configured).
- **LLM mode**: with a real provider, the model may occasionally pick an
  inappropriate tool or mis-fill an argument; tool schemas + validation +
  the approval gate bound the blast radius, but users should still review
  proposed changes.
- **Reminders**: delivered via polling (APScheduler marks them due; the UI
  polls). No push notifications.

## 6. Data & privacy notes

- The seeded demo account contains only synthetic data.
- Deleting your account cascades to all owned rows.
- Memory entries are visible and deletable in Settings at any time.
