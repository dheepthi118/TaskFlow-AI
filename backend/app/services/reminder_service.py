"""Reminder service: CRUD plus APScheduler-driven delivery.

SQLite stores datetimes as naive strings (no timezone suffix).  Every
function that returns a Reminder object calls _stamp_utc() before returning,
so callers — FastAPI response serializers, orjson, Pydantic validators — always
see timezone-aware UTC datetimes.  This prevents the missing-Z bug in API
responses that caused browsers to mis-parse times as local rather than UTC.
"""
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Reminder

logger = logging.getLogger("taskflow.reminders")


def _stamp_utc(reminder: Reminder) -> Reminder:
    """Attach tzinfo=UTC to any naive datetime fields on a Reminder row.

    SQLite DateTime columns return naive datetime objects. This function
    mutates the Python-side attributes only (not the DB row) so that
    JSON serialisers always emit a Z-suffixed ISO string.
    """
    if reminder.remind_at is not None and reminder.remind_at.tzinfo is None:
        reminder.remind_at = reminder.remind_at.replace(tzinfo=timezone.utc)
    if reminder.created_at is not None and reminder.created_at.tzinfo is None:
        reminder.created_at = reminder.created_at.replace(tzinfo=timezone.utc)
    return reminder


def create_reminder(db: Session, user_id: int, title: str, message: str, kind: str,
                    remind_at: datetime) -> Reminder:
    # Ensure the value going INTO the DB is UTC-aware
    if remind_at.tzinfo is None:
        remind_at = remind_at.replace(tzinfo=timezone.utc)
    reminder = Reminder(
        user_id=user_id, title=title, message=message,
        kind=kind, remind_at=remind_at,
    )
    db.add(reminder)
    db.commit()
    db.refresh(reminder)
    # db.refresh() re-reads from SQLite and strips tzinfo — restore it
    return _stamp_utc(reminder)


def get_reminders(db: Session, user_id: int, upcoming_only: bool = False) -> list[Reminder]:
    q = select(Reminder).where(Reminder.user_id == user_id)
    if upcoming_only:
        q = q.where(
            Reminder.remind_at >= datetime.now(timezone.utc),
            Reminder.delivered == False,  # noqa: E712
        )
    reminders = list(db.scalars(q.order_by(Reminder.remind_at)))
    # Stamp UTC on every row returned from SQLite
    return [_stamp_utc(r) for r in reminders]


def delete_reminder(db: Session, user_id: int, reminder_id: int) -> bool:
    reminder = db.scalar(
        select(Reminder).where(
            Reminder.id == reminder_id,
            Reminder.user_id == user_id,
        )
    )
    if not reminder:
        return False
    db.delete(reminder)
    db.commit()
    return True


def deliver_due_reminders() -> int:
    """Mark due reminders as delivered (called by APScheduler every minute).

    'Delivery' means the reminder's delivered flag becomes True, making it
    visible via GET /api/reminders?due=true, which the frontend polls to fire
    browser and in-app notifications.

    Returns the count of reminders that became due this tick.
    """
    from app.database.database import SessionLocal

    db = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        # remind_at stored without tz → treat as UTC for comparison
        due = db.scalars(
            select(Reminder).where(
                Reminder.delivered == False,  # noqa: E712
                Reminder.remind_at <= now,
                Reminder.remind_at >= now - timedelta(hours=24),
            )
        ).all()
        for r in due:
            r.delivered = True
            logger.info(
                "Reminder due for user %s: %s (remind_at=%s UTC)",
                r.user_id, r.title, r.remind_at,
            )
        db.commit()
        return len(due)
    except Exception:
        db.rollback()
        logger.exception("Reminder delivery failed")
        return 0
    finally:
        db.close()
