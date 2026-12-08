"""Reminder notification scheduling."""

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import select

from app.database import get_session
from app.reminders.models import Reminder
from app.reminders.schemas import (
    ReminderNotification,
    ReminderNotificationStage,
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


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def schedule_reminder(
    reminder: Reminder,
    now: datetime | None = None,
) -> Reminder:
    """Set the first notification time for a new reminder."""
    current_time = _as_utc(now or datetime.now(timezone.utc))
    due_at = _as_utc(reminder.due_at)
    before_due_at = due_at - timedelta(minutes=15)

    if before_due_at > current_time:
        reminder.next_notification_at = before_due_at
        reminder.next_notification_stage = ReminderNotificationStage.BEFORE_DUE.value
    elif due_at >= current_time:
        reminder.next_notification_at = due_at
        reminder.next_notification_stage = ReminderNotificationStage.DUE.value
    else:
        reminder.next_notification_at = current_time
        reminder.next_notification_stage = ReminderNotificationStage.OVERDUE.value

    return reminder


def collect_due_notifications(
    now: datetime | None = None,
) -> list[ReminderNotification]:
    """Return due alerts and advance each pending reminder's next alert."""
    current_time = _as_utc(now or datetime.now(timezone.utc))

    statement = (
        select(Reminder)
        .where(
            Reminder.status == ReminderStatus.pending.value,
            Reminder.next_notification_at.is_not(None),
            Reminder.next_notification_at <= current_time,
        )
        .order_by(Reminder.next_notification_at)
        .limit(100)
    )

    notifications: list[ReminderNotification] = []

    with _session_scope() as session:
        try:
            reminders = list(session.scalars(statement).all())

            for reminder in reminders:
                stage = ReminderNotificationStage(
                    reminder.next_notification_stage
                )
                due_at = _as_utc(reminder.due_at)

                notifications.append(
                    ReminderNotification(
                        id=uuid4(),
                        reminder_id=reminder.id,
                        title=reminder.title,
                        due_at=due_at,
                        stage=stage,
                        notified_at=current_time,
                    )
                )

                if stage == ReminderNotificationStage.BEFORE_DUE:
                    reminder.next_notification_at = due_at
                    reminder.next_notification_stage = (
                        ReminderNotificationStage.DUE.value
                    )
                else:
                    reminder.next_notification_at = (
                        current_time + timedelta(hours=1)
                    )
                    reminder.next_notification_stage = (
                        ReminderNotificationStage.OVERDUE.value
                    )

            if reminders:
                session.commit()

        except Exception:
            session.rollback()
            raise

    return notifications