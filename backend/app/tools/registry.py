"""Agent tool registry: 18 typed tools with JSON schemas.

Each tool takes (db, user, **kwargs). Consequential tools (calendar
mutations, email send, task deletion) do NOT execute directly; they create
a PendingApproval row instead. The LLM can only call tools by name with
validated arguments; it never touches SQL or the filesystem.
"""
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AgentMemory, CalendarEvent, EmailDraft, Note, PendingApproval, Task, User, UserPreference,
)
from app.schemas.schemas import EmailGenerateIn
from app.services import (
    calendar_service, email_service, note_service, planner_service, reminder_service, task_service,
)

logger = logging.getLogger("taskflow.tools")

TOOLS: dict = {}


def tool(name: str, description: str, parameters: dict):
    def decorator(fn):
        TOOLS[name] = {"fn": fn, "description": description, "parameters": parameters}
        return fn
    return decorator


def list_tool_schemas() -> list[dict]:
    return [
        {"name": name, "description": spec["description"], "parameters": spec["parameters"]}
        for name, spec in TOOLS.items()
    ]


def execute_tool(db: Session, user: User, name: str, args: dict) -> dict:
    spec = TOOLS.get(name)
    if spec is None:
        return {"ok": False, "error": f"Unknown tool '{name}'"}
    try:
        return spec["fn"](db, user, **args)
    except TypeError as exc:
        return {"ok": False, "error": f"Invalid arguments for {name}: {exc}"}
    except Exception as exc:  # tool failure containment
        logger.exception("Tool %s failed", name)
        db.rollback()
        return {"ok": False, "error": f"Tool '{name}' failed: {exc}"}


# ---------------------------------------------------------------------------
# Task tools (1-4)
# ---------------------------------------------------------------------------

@tool(
    "create_task",
    "Create a task for the current user. Use for natural-language task creation.",
    {
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "description": {"type": "string"},
            "priority": {"type": "string", "enum": ["high", "medium", "low"]},
            "category": {"type": "string"},
            "estimated_minutes": {"type": "integer"},
            "deadline": {"type": "string", "description": "ISO 8601 datetime or empty"},
        },
        "required": ["title"],
    },
)
def tool_create_task(db: Session, user: User, title: str, description: str = "",
                     priority: str = "medium", category: str = "General",
                     estimated_minutes: int = 60, deadline: str | None = None) -> dict:
    dl = None
    if deadline:
        try:
            dl = datetime.fromisoformat(deadline.replace("Z", "+00:00"))
        except ValueError:
            pass
    task = task_service.create_task(
        db, user.id, title=title, description=description, priority=priority,
        category=category, estimated_minutes=estimated_minutes, deadline=dl,
    )
    return {"ok": True, "task_id": task.id, "title": task.title,
            "deadline": task.deadline.isoformat() if task.deadline else None}


@tool(
    "update_task",
    "Update a task owned by the current user (deadline, priority, status, etc.).",
    {
        "type": "object",
        "properties": {
            "task_id": {"type": "integer"},
            "title": {"type": "string"},
            "priority": {"type": "string", "enum": ["high", "medium", "low"]},
            "status": {"type": "string", "enum": ["pending", "in_progress", "completed"]},
            "estimated_minutes": {"type": "integer"},
            "deadline": {"type": "string", "description": "ISO 8601 datetime or empty"},
            "description": {"type": "string"},
        },
        "required": ["task_id"],
    },
)
def tool_update_task(db: Session, user: User, task_id: int, **updates) -> dict:
    if "deadline" in updates and updates["deadline"]:
        try:
            updates["deadline"] = datetime.fromisoformat(str(updates["deadline"]).replace("Z", "+00:00"))
        except ValueError:
            updates["deadline"] = None
    task = task_service.update_task(db, user.id, task_id, updates)
    if not task:
        return {"ok": False, "error": "Task not found"}
    return {"ok": True, "task_id": task.id, "status": task.status, "deadline": str(task.deadline)}


@tool(
    "delete_task",
    "Request deletion of a task. Consequential: requires human approval before executing.",
    {
        "type": "object",
        "properties": {"task_id": {"type": "integer"}, "reason": {"type": "string"}},
        "required": ["task_id"],
    },
)
def tool_delete_task(db: Session, user: User, task_id: int, reason: str = "") -> dict:
    task = db.scalar(select(Task).where(Task.id == task_id, Task.user_id == user.id))
    if not task:
        return {"ok": False, "error": "Task not found"}
    approval = PendingApproval(
        user_id=user.id, action_type="delete_task", tool_name="delete_task",
        description=f"Delete task '{task.title}'",
        payload={"task_id": task_id, "title": task.title, "reason": reason},
    )
    db.add(approval)
    db.commit()
    db.refresh(approval)
    return {"ok": True, "pending_approval_id": approval.id, "requires_approval": True,
            "message": f"Deletion of '{task.title}' is awaiting your approval."}


@tool(
    "get_tasks",
    "List the current user's tasks, optionally filtered by status, priority, overdue or search text.",
    {
        "type": "object",
        "properties": {
            "status": {"type": "string", "enum": ["pending", "in_progress", "completed"]},
            "priority": {"type": "string", "enum": ["high", "medium", "low"]},
            "overdue": {"type": "boolean"},
            "upcoming_days": {"type": "integer"},
            "search": {"type": "string"},
            "suggest_next": {"type": "boolean", "description": "Also return the single best next task"},
        },
    },
)
def tool_get_tasks(db: Session, user: User, status: str | None = None, priority: str | None = None,
                   overdue: bool = False, upcoming_days: int | None = None,
                   search: str | None = None, suggest_next: bool = False) -> dict:
    tasks = task_service.get_tasks(db, user.id, status=status, priority=priority,
                                   overdue=overdue, upcoming_days=upcoming_days, search=search)
    result = {
        "ok": True,
        "count": len(tasks),
        "tasks": [
            {
                "id": t.id, "title": t.title, "priority": t.priority, "status": t.status,
                "deadline": str(t.deadline) if t.deadline else None,
                "estimated_minutes": t.estimated_minutes, "category": t.category,
                "overdue": bool(t.deadline and t.deadline < datetime.now(timezone.utc) and t.status != "completed"),
            }
            for t in tasks
        ],
    }
    if suggest_next:
        best = task_service.suggest_next_task(db, user.id)
        result["next_best"] = (
            {"id": best.id, "title": best.title, "priority": best.priority,
             "deadline": str(best.deadline) if best.deadline else None}
            if best else None
        )
    return result


@tool(
    "search_tasks",
    "Search the user's tasks by keyword in title or description.",
    {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
)
def tool_search_tasks(db: Session, user: User, query: str) -> dict:
    tasks = task_service.get_tasks(db, user.id, search=query)
    return {"ok": True, "count": len(tasks),
            "tasks": [{"id": t.id, "title": t.title, "status": t.status, "priority": t.priority} for t in tasks]}


# ---------------------------------------------------------------------------
# Planner tools (6)
# ---------------------------------------------------------------------------

@tool(
    "generate_daily_plan",
    "Generate an optimised daily plan: retrieves pending tasks, availability, calendar events, and packs sessions without overlaps.",
    {"type": "object", "properties": {"date": {"type": "string", "description": "ISO date, default today"}}},
)
def tool_generate_daily_plan(db: Session, user: User, date: str | None = None) -> dict:
    day = None
    if date:
        try:
            from datetime import date as _d
            day = _d.fromisoformat(date[:10])
        except ValueError:
            pass
    plan = planner_service.generate_plan(db, user.id, day)
    plan["ok"] = True
    return plan


# ---------------------------------------------------------------------------
# Calendar tools (7-11)
# ---------------------------------------------------------------------------

@tool(
    "get_calendar_events",
    "List the user's calendar events within an optional date range.",
    {
        "type": "object",
        "properties": {
            "start": {"type": "string", "description": "ISO datetime"},
            "end": {"type": "string", "description": "ISO datetime"},
        },
    },
)
def tool_get_calendar_events(db: Session, user: User, start: str | None = None, end: str | None = None) -> dict:
    s = e = None
    try:
        if start:
            s = datetime.fromisoformat(start.replace("Z", "+00:00"))
        if end:
            e = datetime.fromisoformat(end.replace("Z", "+00:00"))
    except ValueError:
        return {"ok": False, "error": "Invalid datetime format"}
    events = calendar_service.get_events(db, user.id, s, e)
    return {"ok": True, "count": len(events), "events": [
        {"id": ev.id, "title": ev.title, "start_time": str(ev.start_time),
         "end_time": str(ev.end_time), "event_type": ev.event_type} for ev in events
    ]}


def _make_event_approval(db: Session, user: User, action: str, description: str, payload: dict) -> dict:
    approval = PendingApproval(
        user_id=user.id, action_type=action, tool_name=action,
        description=description, payload=payload,
    )
    db.add(approval)
    db.commit()
    db.refresh(approval)
    return {"ok": True, "pending_approval_id": approval.id, "requires_approval": True,
            "message": description + " — awaiting your approval."}


@tool(
    "create_calendar_event",
    "Propose a new calendar event. Consequential: creates a pending approval; the event is only created after the user approves.",
    {
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "start_time": {"type": "string", "description": "ISO 8601 datetime"},
            "end_time": {"type": "string", "description": "ISO 8601 datetime"},
            "event_type": {"type": "string", "enum": ["study", "work", "meeting", "personal", "break"]},
            "description": {"type": "string"},
        },
        "required": ["title", "start_time", "end_time"],
    },
)
def tool_create_calendar_event(db: Session, user: User, title: str, start_time: str, end_time: str,
                               event_type: str = "personal", description: str = "") -> dict:
    try:
        s = datetime.fromisoformat(start_time.replace("Z", "+00:00"))
        e = datetime.fromisoformat(end_time.replace("Z", "+00:00"))
    except ValueError:
        return {"ok": False, "error": "Invalid datetime format"}
    conflicts = calendar_service.find_conflicts(db, user.id, s, e)
    if conflicts:
        return {
            "ok": False,
            "error": "Scheduling conflict detected",
            "conflicts": [{"id": c.id, "title": c.title, "start": str(c.start_time), "end": str(c.end_time)} for c in conflicts],
            "hint": "Propose a different time or ask the user how to resolve the conflict.",
        }
    payload = {"title": title, "start_time": start_time, "end_time": end_time,
               "event_type": event_type, "description": description}
    return _make_event_approval(
        db, user, "create_calendar_event",
        f"Create calendar event '{title}' ({s.strftime('%d %b %H:%M')} – {e.strftime('%H:%M')})",
        payload,
    )


@tool(
    "update_calendar_event",
    "Propose a calendar event update. Consequential: requires human approval.",
    {
        "type": "object",
        "properties": {
            "event_id": {"type": "integer"},
            "title": {"type": "string"},
            "start_time": {"type": "string"},
            "end_time": {"type": "string"},
        },
        "required": ["event_id"],
    },
)
def tool_update_calendar_event(db: Session, user: User, event_id: int, title: str | None = None,
                               start_time: str | None = None, end_time: str | None = None) -> dict:
    event = db.scalar(select(CalendarEvent).where(
        CalendarEvent.id == event_id, CalendarEvent.user_id == user.id))
    if not event:
        return {"ok": False, "error": "Event not found"}
    payload: dict = {"event_id": event_id}
    if title:
        payload["title"] = title
    if start_time:
        payload["start_time"] = start_time
    if end_time:
        payload["end_time"] = end_time
    return _make_event_approval(db, user, "update_calendar_event",
                                f"Update calendar event '{event.title}' (#{event_id})", payload)


@tool(
    "delete_calendar_event",
    "Propose deleting a calendar event. Consequential: requires human approval.",
    {"type": "object", "properties": {"event_id": {"type": "integer"}, "reason": {"type": "string"}}, "required": ["event_id"]},
)
def tool_delete_calendar_event(db: Session, user: User, event_id: int, reason: str = "") -> dict:
    event = db.scalar(select(CalendarEvent).where(
        CalendarEvent.id == event_id, CalendarEvent.user_id == user.id))
    if not event:
        return {"ok": False, "error": "Event not found"}
    return _make_event_approval(db, user, "delete_calendar_event",
                                 f"Delete calendar event '{event.title}'", {"event_id": event_id, "reason": reason})


@tool(
    "detect_schedule_conflicts",
    "Detect overlaps between a proposed time range and existing calendar events.",
    {
        "type": "object",
        "properties": {
            "start_time": {"type": "string"},
            "end_time": {"type": "string"},
            "event_id": {"type": "integer", "description": "Exclude this event (when updating)"},
        },
        "required": ["start_time", "end_time"],
    },
)
def tool_detect_schedule_conflicts(db: Session, user: User, start_time: str, end_time: str,
                                   event_id: int | None = None) -> dict:
    try:
        s = datetime.fromisoformat(start_time.replace("Z", "+00:00"))
        e = datetime.fromisoformat(end_time.replace("Z", "+00:00"))
    except ValueError:
        return {"ok": False, "error": "Invalid datetime format"}
    conflicts = calendar_service.find_conflicts(db, user.id, s, e, exclude_id=event_id)
    return {"ok": True, "has_conflicts": bool(conflicts), "conflicts": [
        {"id": c.id, "title": c.title, "start": str(c.start_time), "end": str(c.end_time)}
        for c in conflicts
    ]}


# ---------------------------------------------------------------------------
# Email tools (12-13)
# ---------------------------------------------------------------------------

@tool(
    "create_email_draft",
    "Generate and save a professional email draft. Drafts are only stored; nothing is ever sent automatically.",
    {
        "type": "object",
        "properties": {
            "purpose": {"type": "string", "enum": ["internship", "meeting_request", "follow_up", "reply", "custom"]},
            "recipient": {"type": "string"},
            "key_points": {"type": "string"},
            "tone": {"type": "string", "description": "e.g. professional, friendly, formal"},
            "context": {"type": "string"},
        },
        "required": ["purpose"],
    },
)
def tool_create_email_draft(db: Session, user: User, purpose: str, recipient: str = "",
                            key_points: str = "", tone: str = "professional", context: str = "") -> dict:
    generated = email_service.generate_draft(purpose, recipient, key_points, tone, context, user.full_name)
    draft = EmailDraft(user_id=user.id, subject=generated["subject"], to=recipient,
                       body=generated["body"], tone=tone)
    db.add(draft)
    db.commit()
    db.refresh(draft)
    return {"ok": True, "draft_id": draft.id, "subject": draft.subject, "body": draft.body,
            "note": "Draft saved. Sending requires explicit approval and is disabled in mock mode."}


@tool(
    "get_email_drafts",
    "List saved email drafts.",
    {"type": "object", "properties": {}},
)
def tool_get_email_drafts(db: Session, user: User) -> dict:
    drafts = db.scalars(select(EmailDraft).where(
        EmailDraft.user_id == user.id).order_by(EmailDraft.updated_at.desc())).all()
    return {"ok": True, "count": len(drafts), "drafts": [
        {"id": d.id, "subject": d.subject, "to": d.to, "tone": d.tone, "status": d.status,
         "preview": d.body[:120]} for d in drafts
    ]}


# ---------------------------------------------------------------------------
# Notes tools (14-15)
# ---------------------------------------------------------------------------

@tool(
    "summarise_notes",
    "Summarise a block of notes or a saved note by id, extracting key points.",
    {
        "type": "object",
        "properties": {
            "note_id": {"type": "integer", "description": "Existing note id"},
            "text": {"type": "string", "description": "Raw note text if no note_id"},
        },
    },
)
def tool_summarise_notes(db: Session, user: User, note_id: int | None = None, text: str = "") -> dict:
    content = text
    if note_id:
        note = db.scalar(select(Note).where(Note.id == note_id, Note.user_id == user.id))
        if not note:
            return {"ok": False, "error": "Note not found"}
        content = note.content
    if not content.strip():
        return {"ok": False, "error": "No note content supplied"}
    result = note_service.summarise(content)
    return {"ok": True, **result}


@tool(
    "extract_action_items",
    "Extract action items from notes and optionally create tasks for them.",
    {
        "type": "object",
        "properties": {
            "note_id": {"type": "integer"},
            "text": {"type": "string"},
            "create_tasks": {"type": "boolean", "description": "Create a task per action item"},
        },
    },
)
def tool_extract_action_items(db: Session, user: User, note_id: int | None = None,
                              text: str = "", create_tasks: bool = False) -> dict:
    content = text
    if note_id:
        note = db.scalar(select(Note).where(Note.id == note_id, Note.user_id == user.id))
        if not note:
            return {"ok": False, "error": "Note not found"}
        content = note.content
    if not content.strip():
        return {"ok": False, "error": "No note content supplied"}
    items = note_service.extract_action_items(content)
    created = []
    if create_tasks and items:
        for item in items:
            task = task_service.create_task(db, user.id, title=item[:280], category="From notes",
                                            priority="medium", estimated_minutes=45)
            created.append(task.id)
    return {"ok": True, "action_items": items, "created_task_ids": created}


# ---------------------------------------------------------------------------
# Reminder tool (16)
# ---------------------------------------------------------------------------

@tool(
    "create_reminder",
    "Create a reminder for the user at a specific time.",
    {
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "remind_at": {"type": "string", "description": "ISO 8601 datetime"},
            "message": {"type": "string"},
            "kind": {"type": "string", "enum": ["task", "deadline", "meeting", "custom"]},
        },
        "required": ["title", "remind_at"],
    },
)
def tool_create_reminder(db: Session, user: User, title: str, remind_at: str,
                         message: str = "", kind: str = "custom") -> dict:
    from app.services.reminder_service import create_reminder as _create
    try:
        when = datetime.fromisoformat(remind_at.replace("Z", "+00:00"))
    except ValueError:
        return {"ok": False, "error": "Invalid datetime format"}
    reminder = _create(db, user.id, title=title, message=message, kind=kind, remind_at=when)
    return {"ok": True, "reminder_id": reminder.id, "remind_at": str(reminder.remind_at)}


# ---------------------------------------------------------------------------
# Preference tools (17-18)
# ---------------------------------------------------------------------------

def _prefs_out(p: UserPreference) -> dict:
    return {
        "work_start": p.work_start, "work_end": p.work_end,
        "preferred_meeting_minutes": p.preferred_meeting_minutes,
        "break_minutes": p.break_minutes, "max_focus_block_minutes": p.max_focus_block_minutes,
        "morning_person": p.morning_person,
        "study_goal_minutes_per_day": p.study_goal_minutes_per_day,
        "weekend_study": p.weekend_study, "notes": p.notes,
    }


@tool(
    "get_user_preferences",
    "Retrieve the user's stored scheduling and productivity preferences.",
    {"type": "object", "properties": {}},
)
def tool_get_user_preferences(db: Session, user: User) -> dict:
    p = db.scalar(select(UserPreference).where(UserPreference.user_id == user.id))
    if not p:
        return {"ok": True, "preferences": None, "note": "No preferences set yet; defaults apply."}
    return {"ok": True, "preferences": _prefs_out(p)}


@tool(
    "update_user_preferences",
    "Update the user's scheduling and productivity preferences.",
    {
        "type": "object",
        "properties": {
            "work_start": {"type": "string", "description": "HH:MM"},
            "work_end": {"type": "string", "description": "HH:MM"},
            "preferred_meeting_minutes": {"type": "integer"},
            "break_minutes": {"type": "integer"},
            "max_focus_block_minutes": {"type": "integer"},
            "morning_person": {"type": "boolean"},
            "study_goal_minutes_per_day": {"type": "integer"},
            "weekend_study": {"type": "boolean"},
            "notes": {"type": "string"},
        },
    },
)
def tool_update_user_preferences(db: Session, user: User, **updates) -> dict:
    p = db.scalar(select(UserPreference).where(UserPreference.user_id == user.id))
    if not p:
        p = UserPreference(user_id=user.id)
        db.add(p)
    allowed = {"work_start", "work_end", "preferred_meeting_minutes", "break_minutes",
               "max_focus_block_minutes", "morning_person", "study_goal_minutes_per_day",
               "weekend_study", "notes"}
    for key, value in updates.items():
        if key in allowed and value is not None:
            setattr(p, key, value)
    db.commit()
    return {"ok": True, "preferences": _prefs_out(p)}
