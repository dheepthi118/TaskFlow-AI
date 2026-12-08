# TaskFlow AI — User Guide

## Getting started

1. Start the backend: `uvicorn app.main:app --reload --port 8000`
2. Start the frontend: `npm run dev` (in `frontend/`)
3. Open http://localhost:5173 and sign in with the demo account
   (demo@taskflow.ai / Demo1234!) or register a new account.

## The AI Assistant

Type natural-language instructions:

- “Plan my day” — generates the optimised daily plan
- “I have three assignments due this week. Organise them.” — creates tasks
- “Schedule two hours for Python practice tomorrow at 4pm” — proposes a
  calendar event (approval required)
- “Remind me about my project tomorrow” — creates a reminder
- “Show my pending tasks” / “What should I complete first?”
- “Draft an email requesting an internship opportunity”
- “Summarise these meeting notes: …”

Tool calls are shown as collapsible entries under each reply. If a proposal
needs approval, an approval card appears in the right panel: review the
proposed change, optionally edit values, then Approve or Reject. Nothing
happens until you choose.

## Daily Planner

Generates a morning/afternoon/evening schedule from your pending tasks,
preferences and existing events. Breaks are inserted between long focus
blocks. Tasks that don't fit are listed with the remaining minutes. Use the
date picker + Generate to plan another day.

## My Tasks

Full CRUD with subtasks, priority, category, deadlines and estimated
duration. Filter by status/overdue, search, and sort by deadline, priority
or creation. Toggle completion with the circle icon.

## Calendar

Month/week/day views (FullCalendar). Click a day to create, click an event
to edit, drag to move. Conflict detection runs while you fill the form and
again on save; conflicting saves are rejected with the clashing event names.

## Email Drafts

Choose a purpose (internship, meeting request, follow-up, reply, custom),
add key points and tone, and generate. Edit, copy, or request sending —
sending creates an approval request and, even then, mock mode never
transmits anything.

## Notes

Create/paste notes, then click Summarise for a summary, key points and
action items. Everything is extracted from your own text; AI-generated
labels are marked. Convert action items to tasks with one click.

## Reminders

Create task/deadline/meeting/custom reminders. Due reminders raise a red
notification panel; the sidebar shows a due count badge.

## Analytics & Dashboard

All statistics are computed from the database (no hardcoded numbers):
totals, completion rate, overdue, 7-day completion chart, priority split,
category breakdown, weekly productivity and completion trend.

## Settings

Update your profile, configure the agent's scheduling preferences (working
hours, meeting/break length, focus limits), and view/edit/delete the agent's
long-term memories. Telling the assistant things like “I work 9 to 6” or
“I prefer 15-minute breaks” also updates preferences automatically.
