"""Task CRUD helpers shared by API routes and agent tools."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.dates import as_utc
from app.models import Subtask, Task, User


def _utc(d: datetime | None) -> datetime | None:
    if d is None:
        return None
    if d.tzinfo is None:
        return d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc)


def create_task(db: Session, user_id: int, **kwargs) -> Task:
    subtasks = kwargs.pop("subtasks", [])
    kwargs["deadline"] = _utc(kwargs.get("deadline"))
    task = Task(user_id=user_id, **kwargs)
    db.add(task)
    db.flush()
    for s in subtasks:
        db.add(Subtask(task_id=task.id, title=s.get("title", "Subtask"), done=bool(s.get("done", False))))
    db.commit()
    db.refresh(task)
    return task


def update_task(db: Session, user_id: int, task_id: int, updates: dict) -> Task | None:
    task = db.scalar(select(Task).where(Task.id == task_id, Task.user_id == user_id))
    if not task:
        return None
    subtasks = updates.pop("subtasks", None)
    for key, value in updates.items():
        if value is None and key != "deadline":
            continue
        if key == "deadline":
            value = _utc(value)
        setattr(task, key, value)
    if updates.get("status") == "completed" and not task.completed_at:
        task.completed_at = datetime.now(timezone.utc)
    if subtasks is not None:
        for existing in list(task.subtasks):
            db.delete(existing)
        db.flush()
        for s in subtasks:
            db.add(Subtask(task_id=task.id, title=s.get("title", "Subtask"), done=bool(s.get("done", False))))
    db.commit()
    db.refresh(task)
    return task


def delete_task(db: Session, user_id: int, task_id: int) -> bool:
    task = db.scalar(select(Task).where(Task.id == task_id, Task.user_id == user_id))
    if not task:
        return False
    db.delete(task)
    db.commit()
    return True


def get_tasks(
    db: Session, user_id: int,
    status: str | None = None,
    priority: str | None = None,
    category: str | None = None,
    search: str | None = None,
    overdue: bool = False,
    upcoming_days: int | None = None,
    sort_by: str = "deadline",
    order: str = "asc",
) -> list[Task]:
    q = select(Task).where(Task.user_id == user_id)
    now = datetime.now(timezone.utc)
    if status:
        q = q.where(Task.status == status)
    if priority:
        q = q.where(Task.priority == priority)
    if category:
        q = q.where(Task.category == category)
    if search:
        like = f"%{search.lower()}%"
        q = q.where(or_(Task.title.ilike(like), Task.description.ilike(like)))
    if overdue:
        q = q.where(Task.deadline != None, Task.deadline < now, Task.status != "completed")  # noqa: E711
    if upcoming_days:
        q = q.where(
            Task.deadline != None,  # noqa: E711
            Task.deadline >= now,
            Task.deadline <= now + timedelta(days=upcoming_days),
        )
    direction = Task.deadline.asc() if order == "asc" else Task.deadline.desc()
    if sort_by == "priority":
        priority_rank = {"high": 0, "medium": 1, "low": 2}
        tasks = list(db.scalars(q))
        tasks.sort(key=lambda t: (priority_rank.get(t.priority, 1), t.deadline or datetime.max.replace(tzinfo=timezone.utc)))
        return tasks
    if sort_by == "created":
        direction = Task.created_at.asc() if order == "asc" else Task.created_at.desc()
    return list(db.scalars(q.order_by(direction)))


def suggest_next_task(db: Session, user_id: int) -> Task | None:
    """Highest urgency: overdue first, then nearest deadline among high/medium."""
    from app.core.dates import as_utc
    now = datetime.now(timezone.utc)
    tasks = get_tasks(db, user_id, status="pending")
    if not tasks:
        return None
    def score(t: Task) -> tuple:
        deadline = as_utc(t.deadline)
        overdue = 1 if (deadline and deadline < now) else 0
        priority = {"high": 0, "medium": 1, "low": 2}.get(t.priority, 1)
        due = (deadline or datetime.max.replace(tzinfo=timezone.utc)).timestamp()
        return (-overdue, priority, due)
    return sorted(tasks, key=score)[0]
