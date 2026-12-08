"""Reminders, approvals, preferences, memory, dashboard and activity endpoints."""
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, log_activity
from app.core.dates import as_utc
from app.database.database import get_db
from app.memory import long_term
from app.models import (
    ActivityLog, Note, PendingApproval, Task, User, UserPreference,
)
from app.schemas.schemas import (
    ApprovalActionIn, ApprovalOut, PreferencesIn, PreferencesOut,
    ReminderIn, ReminderOut,
)
from app.services import approval_service, calendar_service, reminder_service, task_service

router = APIRouter(prefix="/api", tags=["reminders", "approvals", "preferences", "dashboard"])


# ------------------------------------------------------------------ reminders
@router.get("/reminders", response_model=list[ReminderOut])
def list_reminders(upcoming_only: bool = Query(False, alias="upcoming"),
                   due: bool = Query(False, description="Only reminders due now"),
                   user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    reminders = reminder_service.get_reminders(db, user.id, upcoming_only=upcoming_only)
    if due:
        now = datetime.now(timezone.utc)
        reminders = [r for r in reminders if (as_utc(r.remind_at) or now) <= now]
    # Convert to Pydantic models immediately so tzinfo is captured before any
    # subsequent db operation can expire the SQLAlchemy attributes.
    return [ReminderOut.model_validate(r) for r in reminders]


@router.post("/reminders", response_model=ReminderOut, status_code=201)
def create_reminder(payload: ReminderIn, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    reminder = reminder_service.create_reminder(
        db, user.id, title=payload.title, message=payload.message,
        kind=payload.kind, remind_at=payload.remind_at)
    # Serialise BEFORE log_activity — that call does db.commit() which expires
    # all ORM objects in the session, causing SQLAlchemy to re-read remind_at
    # from SQLite as a naive datetime (no tzinfo). Converting to Pydantic here
    # captures the UTC-aware value that _stamp_utc() just set.
    out = ReminderOut.model_validate(reminder)
    log_activity(db, user.id, "user", "create_reminder", reminder.title)
    return out


@router.delete("/reminders/{reminder_id}", status_code=204)
def delete_reminder(reminder_id: int, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    if not reminder_service.delete_reminder(db, user.id, reminder_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Reminder not found")
    return None


# ------------------------------------------------------------------ approvals
@router.get("/approvals", response_model=list[ApprovalOut])
def list_approvals(status_filter: str = Query("pending", alias="status"),
                    user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [ApprovalOut.model_validate(a) for a in
            approval_service.list_approvals(db, user.id, status_filter)]


@router.post("/approvals/{approval_id}/approve")
def approve(approval_id: int, payload: ApprovalActionIn,
            user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    approval = db.scalar(select(PendingApproval).where(
        PendingApproval.id == approval_id, PendingApproval.user_id == user.id))
    if not approval:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Approval not found")
    if approval.status != "pending":
        raise HTTPException(status.HTTP_409_CONFLICT, f"Approval already {approval.status}")
    try:
        result = approval_service.execute(db, user, approval, payload.edited_payload)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))

    ok = result.get("ok", False)
    # Use "executed" on success, "failed" on failure — approval row reflects reality.
    approval.status = "executed" if ok else "failed"
    approval.result = result
    approval.resolved_at = datetime.now(timezone.utc)
    db.commit()
    log_activity(db, user.id, "agent", f"approve_{approval.action_type}",
                 str(result)[:500])
    return {"ok": ok, "result": result}


@router.post("/approvals/{approval_id}/reject")
def reject(approval_id: int, user: User = Depends(get_current_user),
           db: Session = Depends(get_db)):
    approval = db.scalar(select(PendingApproval).where(
        PendingApproval.id == approval_id, PendingApproval.user_id == user.id))
    if not approval:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Approval not found")
    if approval.status != "pending":
        raise HTTPException(status.HTTP_409_CONFLICT, f"Approval already {approval.status}")
    approval.status = "rejected"
    approval.resolved_at = datetime.now(timezone.utc)
    db.commit()
    log_activity(db, user.id, "agent", f"reject_{approval.action_type}")
    return {"ok": True, "message": "Action rejected. Nothing was executed."}


# ------------------------------------------------------------------ preferences
@router.get("/preferences", response_model=PreferencesOut)
def get_preferences(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = db.scalar(select(UserPreference).where(UserPreference.user_id == user.id))
    if not p:
        p = UserPreference(user_id=user.id)
        db.add(p)
        db.commit()
        db.refresh(p)
    return PreferencesOut.model_validate(p)


@router.put("/preferences", response_model=PreferencesOut)
def update_preferences(payload: PreferencesIn, user: User = Depends(get_current_user),
                        db: Session = Depends(get_db)):
    p = db.scalar(select(UserPreference).where(UserPreference.user_id == user.id))
    if not p:
        p = UserPreference(user_id=user.id)
        db.add(p)
    for key, value in payload.model_dump().items():
        setattr(p, key, value)
    db.commit()
    db.refresh(p)
    log_activity(db, user.id, "user", "update_preferences")
    return PreferencesOut.model_validate(p)


# ------------------------------------------------------------------ memory
@router.get("/memory")
def list_memory(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [{"id": m.id, "kind": m.kind, "content": m.content,
             "created_at": m.created_at} for m in long_term.list_memories(db, user.id)]


@router.delete("/memory/{memory_id}", status_code=204)
def delete_memory(memory_id: int, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    if not long_term.delete_memory(db, user.id, memory_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Memory not found")
    return None


@router.post("/memory")
def add_memory(payload: dict, user: User = Depends(get_current_user),
               db: Session = Depends(get_db)):
    content = (payload or {}).get("content", "").strip()
    if not content:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "content required")
    long_term.remember_fact(db, user.id, content, kind=(payload or {}).get("kind", "fact"))
    return {"ok": True}


# ------------------------------------------------------------------ dashboard
@router.get("/dashboard")
def dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    today_end = today_start + timedelta(days=1)

    tasks = task_service.get_tasks(db, user.id)
    total = len(tasks)
    completed = [t for t in tasks if t.status == "completed"]
    pending = [t for t in tasks if t.status != "completed"]
    overdue = [t for t in pending if t.deadline and (as_utc(t.deadline) or now) < now]

    events = calendar_service.get_events(db, user.id, today_start, today_end)

    # Completion by day for the last 7 days (from real data)
    completion_by_day = []
    for i in range(6, -1, -1):
        day = today_start - timedelta(days=i)
        day_end = day + timedelta(days=1)
        count = sum(
            1 for t in completed
            if t.completed_at and day <= (as_utc(t.completed_at) or day) < day_end
        )
        completion_by_day.append({"date": day.date().isoformat(), "completed": count})

    priority_breakdown = {"high": 0, "medium": 0, "low": 0}
    for t in pending:
        priority_breakdown[t.priority if t.priority in priority_breakdown else "medium"] += 1

    upcoming_deadlines = sorted(
        [t for t in pending if t.deadline and (as_utc(t.deadline) or now) >= now],
        key=lambda t: as_utc(t.deadline),
    )[:6]

    activities = list(db.scalars(
        select(ActivityLog).where(ActivityLog.user_id == user.id)
        .order_by(ActivityLog.created_at.desc()).limit(10)))

    return {
        "total_tasks": total,
        "completed_tasks": len(completed),
        "pending_tasks": len(pending),
        "overdue_tasks": len(overdue),
        "today_event_count": len(events),
        "completion_by_day": completion_by_day,
        "priority_breakdown": priority_breakdown,
        "upcoming_deadlines": [
            {"id": t.id, "title": t.title, "deadline": t.deadline.isoformat(),
             "priority": t.priority} for t in upcoming_deadlines],
        "today_events": [
            {"id": e.id, "title": e.title, "start": e.start_time.isoformat(),
             "end": e.end_time.isoformat(), "event_type": e.event_type} for e in events],
        "recent_activities": [
            {"id": a.id, "action": a.action, "actor": a.actor,
             "detail": a.detail, "at": a.created_at.isoformat()} for a in activities],
        "overdue_list": [
            {"id": t.id, "title": t.title, "deadline": t.deadline.isoformat(),
             "priority": t.priority} for t in overdue[:8]],
    }


@router.get("/analytics")
def analytics(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    tasks = task_service.get_tasks(db, user.id)
    completed = [t for t in tasks if t.status == "completed"]

    weekly = []
    for week in range(3, -1, -1):
        week_end = now - timedelta(weeks=week)
        week_start = week_end - timedelta(days=7)
        count = sum(
            1 for t in completed
            if t.completed_at and week_start <= (as_utc(t.completed_at) or week_start) <= week_end
        )
        created = sum(
            1 for t in tasks
            if week_start <= (as_utc(t.created_at) or week_start) <= week_end
        )
        label = "this week" if week == 0 else f"{week} week{'s' if week > 1 else ''} ago"
        weekly.append({"week": label, "completed": count, "created": created})

    priority_breakdown = {"high": 0, "medium": 0, "low": 0}
    for t in tasks:
        if t.status != "completed":
            priority_breakdown[t.priority if t.priority in priority_breakdown else "medium"] += 1

    categories: dict[str, int] = {}
    for t in tasks:
        categories[t.category] = categories.get(t.category, 0) + 1

    return {
        "weekly_completion": weekly,
        "priority_breakdown": priority_breakdown,
        "category_breakdown": [{"category": c, "count": n} for c, n in
                               sorted(categories.items(), key=lambda x: -x[1])],
        "productivity_trend": [
            {"date": as_utc(t.completed_at).date().isoformat(), "count": 1}
            for t in sorted(completed, key=lambda t: as_utc(t.completed_at))
            if t.completed_at
        ][:60],
    }


@router.get("/activities")
def activities(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = list(db.scalars(
        select(ActivityLog).where(ActivityLog.user_id == user.id)
        .order_by(ActivityLog.created_at.desc()).limit(50)))
    return [{"id": a.id, "action": a.action, "actor": a.actor, "detail": a.detail,
             "at": a.created_at.isoformat()} for a in rows]
