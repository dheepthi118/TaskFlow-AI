"""Task CRUD endpoints."""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, log_activity
from app.database.database import get_db
from app.models import Task, User
from app.schemas.schemas import TaskIn, TaskOut, TaskUpdate
from app.services import task_service

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


def _out(task: Task, db: Session) -> TaskOut:
    db.refresh(task)
    return TaskOut.model_validate(task)


@router.get("", response_model=list[TaskOut])
def list_tasks(
    status_filter: str | None = Query(None, alias="status"),
    priority: str | None = None,
    category: str | None = None,
    search: str | None = None,
    overdue: bool = False,
    upcoming_days: int | None = None,
    sort_by: str = "deadline",
    order: str = "asc",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tasks = task_service.get_tasks(
        db, user.id, status=status_filter, priority=priority, category=category,
        search=search, overdue=overdue, upcoming_days=upcoming_days,
        sort_by=sort_by, order=order)
    return [TaskOut.model_validate(t) for t in tasks]


@router.post("", response_model=TaskOut, status_code=201)
def create_task(payload: TaskIn, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    data = payload.model_dump()
    subtasks = [s.model_dump() for s in data.pop("subtasks", [])]
    task = task_service.create_task(db, user.id, subtasks=subtasks, **data)
    log_activity(db, user.id, "user", "create_task", task.title)
    return TaskOut.model_validate(task)


@router.get("/next", response_model=TaskOut | None)
def next_task(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    best = task_service.suggest_next_task(db, user.id)
    return TaskOut.model_validate(best) if best else None


@router.get("/{task_id}", response_model=TaskOut)
def get_task(task_id: int, user: User = Depends(get_current_user),
             db: Session = Depends(get_db)):
    task = db.get(Task, task_id)
    if not task or task.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")
    return TaskOut.model_validate(task)


@router.put("/{task_id}", response_model=TaskOut)
def update_task(task_id: int, payload: TaskUpdate,
                user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    updates = payload.model_dump(exclude_unset=True)
    subtasks = [s.model_dump() for s in updates.pop("subtasks", []) or []] if "subtasks" in updates else None
    if subtasks is not None:
        updates["subtasks"] = subtasks
    task = task_service.update_task(db, user.id, task_id, updates)
    if not task:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")
    log_activity(db, user.id, "user", "update_task", task.title)
    return TaskOut.model_validate(task)


@router.delete("/{task_id}", status_code=204)
def delete_task(task_id: int, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    if not task_service.delete_task(db, user.id, task_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")
    log_activity(db, user.id, "user", "delete_task", f"id={task_id}")
    return None
