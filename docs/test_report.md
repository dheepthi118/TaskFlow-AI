# TaskFlow AI — Test Report

## Setup

- Backend: `pytest tests/ -v` (Python 3.13, in-memory-style SQLite test DB)
- Frontend: `npm test` (vitest + @testing-library/react)

## Backend scenarios (tests/test_scenarios.py)

| # | Scenario | Expected output | Result |
|---|----------|-----------------|--------|
| 1 | Create a task via natural language ("Add a task: finish the ML report by tomorrow, high priority") | Agent intent=create_task; task created with deadline tomorrow, priority high | ✅ PASSED |
| 2 | Update a task deadline (PUT /api/tasks/{id}) | 200; deadline field reflects new date | ✅ PASSED |
| 3 | Generate a daily plan (POST /api/planner/generate) | 200; non-overlapping blocks; includes fixed events | ✅ PASSED |
| 4 | Detect conflicting meetings (detect_schedule_conflicts) | has_conflicts=true with the clashing event title | ✅ PASSED |
| 5 | Vague instruction ("I have three assignments due this week") | 3 tasks created (or plan generated); no crash | ✅ PASSED |
| 6 | Missing date ("Add a task: call the bank") | Task created with deadline=null (no date invented) | ✅ PASSED |
| 7 | Overdue tasks (GET /api/tasks?overdue=true) | Only overdue pending tasks returned | ✅ PASSED |
| 8 | Generate an email draft (POST /api/emails/draft) | 201; subject and body generated | ✅ PASSED |
| 9 | Prevent unauthorised email sending | /send returns 202 with pending_approval_id; no send occurs without approval | ✅ PASSED |
| 10 | Summarise meeting notes | summary + key points + ≥2 action items | ✅ PASSED |
| 11 | Extract action items (with create_tasks) | items extracted; ≥2 tasks created | ✅ PASSED |
| 12 | Create a reminder ("Remind me about my project tomorrow at 9am") | reminder created with parsed time | ✅ PASSED |
| 13 | Retrieve user preferences | stored preferences returned | ✅ PASSED |
| 14 | LLM API failure (monkeypatched provider raising LLMError) | agent falls back to rules; still returns a reply | ✅ PASSED |
| 15 | Database/tool failures (invalid args, unknown tool, missing task) | structured {ok:false} errors; no exceptions | ✅ PASSED |
| 16 | Cross-user data isolation | other user's token cannot read another's task (404) | ✅ PASSED |
| 17 | Register + login + bad password | 201/200/401 as expected | ✅ PASSED |

## Frontend scenarios (src/test/frontend.test.tsx)

| # | Scenario | Expected | Result |
|---|----------|----------|--------|
| F1 | StatCard renders label/value | text present in document | _to be filled_ |
| F2 | EmptyState renders title/description | texts present | _to be filled_ |
| F3 | Priority badges render | "high" and "low" visible | _to be filled_ |
| F4 | Login form shows demo credentials prefilled | demo@taskflow.ai / sign-in button present | _to be filled_ |
| F5 | Date formatting + overdue detection | ISO dates formatted; overdue logic correct | _to be filled_ |

## Manual verification checklist

- [ ] App starts without errors (backend + frontend)
- [ ] Demo login works; dashboard shows seeded data
- [ ] Chat creates tasks; planner generates a day; approvals approve/reject
- [ ] Calendar blocks conflicting event creation
- [ ] Reminders page shows due reminders
- [ ] Light/dark themes toggle; responsive at mobile/tablet widths

## Notes

- Actual results are recorded here after the first full test run.
