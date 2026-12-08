"""Reminder business service."""

from contextlib import contextmanager
from datetime import datetime, timezone

from sqlalchemy import select

from app.database import get_session
from app.reminders.models import Reminder
from app.reminders.scheduler import schedule_reminder
from app.reminders.schemas import (
    ReminderCreateRequest,
    ReminderListQuery,
    ReminderListResponse,
    ReminderResponse,
    ReminderStatus,
)


@contextmanager
def _session_scope():
    session_generator = get_session()
    session = next(session_generator)
    try:
        yield session
    finally:
        session_generator.close()


def _to_response(reminder: Reminder) -> ReminderResponse:
    due_at = reminder.due_at
    if due_at.tzinfo is None:
        due_at = due_at.replace(tzinfo=timezone.utc)

    return ReminderResponse(
        id=reminder.id,
        title=reminder.title,
        due_at=due_at,
        related_task_id=reminder.related_task_id,
        status=ReminderStatus(reminder.status),
    )


def list_reminders(query: ReminderListQuery) -> ReminderListResponse:
    """List reminders, optionally filtered by status."""
    try:
        offset = int(query.cursor) if query.cursor else 0
    except ValueError as exc:
        raise ValueError("cursor must be a non-negative number") from exc

    if offset < 0:
        raise ValueError("cursor must be a non-negative number")

    statement = select(Reminder).order_by(Reminder.due_at, Reminder.id)

    if query.status is not None:
        statement = statement.where(Reminder.status == query.status.value)

    statement = statement.offset(offset).limit(query.limit + 1)

    with _session_scope() as session:
        reminders = list(session.scalars(statement).all())

    has_more = len(reminders) > query.limit
    reminders = reminders[:query.limit]
    next_cursor = str(offset + query.limit) if has_more else None

    return ReminderListResponse(
        items=[_to_response(reminder) for reminder in reminders],
        next_cursor=next_cursor,
    )


def create_reminder(request: ReminderCreateRequest) -> ReminderResponse:
    """Create and persist a reminder."""
    reminder = Reminder(
        title=request.title,
        due_at=request.due_at.astimezone(timezone.utc),
        related_task_id=request.related_task_id,
        status=ReminderStatus.pending.value,
    )
    schedule_reminder(reminder)

    with _session_scope() as session:
        try:
            session.add(reminder)
            session.commit()
            session.refresh(reminder)
        except Exception:
            session.rollback()
            raise

        return _to_response(reminder)