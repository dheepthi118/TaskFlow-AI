# TaskFlow AI — Research Report

## 1. Problem

Students and professionals juggle tasks, deadlines, meetings and notes across
tools. Classic to-do apps record intentions but do not act. An autonomous
agent that understands natural language, plans time, and acts — under human
approval — reduces cognitive load measurably.

## 2. Approaches considered

| Approach | Pros | Cons | Verdict |
|----------|------|------|---------|
| Chatbot with no tools (pure LLM) | Simple | Cannot read/write real data; no persistence | Rejected |
| Scripted workflows (no LLM) | Deterministic | No natural language | Rejected |
| LLM with function calling + approval gate | Natural language, real effects, safe | Complexity, key dependency | **Chosen** |
| Full autonomous (no approval) | Powerful | Unsafe for calendar/email actions | Rejected |

## 3. Agentic design

- **LangGraph** state machine: intent → context → plan → execute →
  validate (conditional retry) → respond. Conditional edges implement the
  retry loop; nodes are bound closures carrying db/user/llm.
- **Tool registry**: 18 tools, each with a JSON schema; execution is a
  dictionary dispatch with full error containment.
- **Dual-mode LLM**: real providers (OpenAI-compatible REST, Gemini
  function calling) with a deterministic mock mode (rule-based NLU) so the
  app is fully functional without keys or network access.
- **Memory**: short-term (rolling conversation window) and long-term
  (structured preferences + free-form facts learned via regex patterns).

## 4. Scheduling algorithm

Greedy priority-deadline packing:
1. Fixed blocks = existing calendar events.
2. Pending tasks sorted by (overdue?, priority weight, deadline).
3. Each task is chunked to max-focus-block minutes; chunks fill the next
   free gap inside working hours; breaks inserted between consecutive focus
   blocks.
4. Non-fitting remains are reported as unscheduled, never overlapped.

Alternatives considered: constraint solver (OR-Tools CP-SAT) and interval
scheduling DP. Both add heavy dependencies for marginal gain at personal
scale; greedy is transparent and explainable ("reason" strings) — a property
that matters for user trust in an agent.

## 5. Natural-language date parsing

Regex cascade: relative keywords (today/tomorrow/next week), weekday names,
"5th December" patterns, 12h/24h clock times, morning/afternoon/evening
defaults. Ambiguity policy: never invent a missing date (task gets
deadline=null and the agent says so).

## 6. Human-in-the-loop

Literature (e.g., "human-in-the-loop" agent design, Askell et al. 2021 on
preference learning; OpenAI function-calling best practices) recommends
gating irreversible or externally-visible actions. Implemented as a
persisted PendingApproval queue with execution re-validation, edit-before-
approve, and full audit logging.

## 7. Summarisation

Extractive TextRank-lite: sentence scoring by keyword density, cue phrases
(decided, deadline, must, assign…), and numeric density; action items via
pattern extraction. Chosen over abstractive LLM summarisation in mock mode
because it never hallucinates — every output sentence is verbatim from the
user's notes.

## 8. Evaluation

- 17 backend pytest scenarios (see test_report.md) covering the required 15
  plus isolation and auth.
- Frontend component/workflow tests (vitest).
- Deterministic mock mode makes agent behaviour reproducible in CI.

## 9. Future work

- Google Calendar sandbox integration (schema field reserved).
- Real SMTP with approval + rate limits.
- Multi-agent decomposition (planner/critic) for large plans.
- Embedding-based memory retrieval for long-term facts.
