"""Calendar event CRUD and conflict detection."""
from datetime import datetime, time, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CalendarEvent, Task


def _utc(d: datetime) -> datetime:
    return d.astimezone(timezone.utc) if d.tzinfo else d.replace(tzinfo=timezone.utc)


def overlaps(a_start, a_end, b_start, b_end) -> bool:
    return a_start < b_end and b_start < a_end


def get_events(db: Session, user_id: int, start: datetime | None = None, end: datetime | None = None) -> list[CalendarEvent]:
    q = select(CalendarEvent).where(CalendarEvent.user_id == user_id)
    if start:
        q = q.where(CalendarEvent.end_time >= _utc(start))
    if end:
        q = q.where(CalendarEvent.start_time <= _utc(end))
    return list(db.scalars(q.order_by(CalendarEvent.start_time)))


def find_conflicts(db: Session, user_id: int, start: datetime, end: datetime, exclude_id: int | None = None) -> list[CalendarEvent]:
    start, end = _utc(start), _utc(end)
    events = get_events(db, user_id, start, end)
    return [
        e for e in events
        if e.id != exclude_id and overlaps(start, end, _utc(e.start_time), _utc(e.end_time))
    ]


def create_event(db: Session, user_id: int, **kwargs) -> CalendarEvent:
    kwargs["start_time"] = _utc(kwargs["start_time"])
    kwargs["end_time"] = _utc(kwargs["end_time"])
    event = CalendarEvent(user_id=user_id, **kwargs)
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


def update_event(db: Session, user_id: int, event_id: int, updates: dict) -> CalendarEvent | None:
    event = db.scalar(select(CalendarEvent).where(CalendarEvent.id == event_id, CalendarEvent.user_id == user_id))
    if not event:
        return None
    for key, value in updates.items():
        if value is None:
            continue
        if key in ("start_time", "end_time"):
            value = _utc(value)
        setattr(event, key, value)
    db.commit()
    db.refresh(event)
    return event


def delete_event(db: Session, user_id: int, event_id: int) -> bool:
    event = db.scalar(select(CalendarEvent).where(CalendarEvent.id == event_id, CalendarEvent.user_id == user_id))
    if not event:
        return False
    db.delete(event)
    db.commit()
    return True


def free_slots(
    db: Session, user_id: int, day: datetime,
    work_start: time = time(9, 0), work_end: time = time(18, 0),
    min_minutes: int = 30,
) -> list[tuple[datetime, datetime]]:
    """Free time windows on the given day, in UTC, considering existing events."""
    day = day.astimezone(timezone.utc)
    day_start = day.replace(hour=work_start.hour, minute=work_start.minute, second=0, microsecond=0)
    day_end = day.replace(hour=work_end.hour, minute=work_end.minute, second=0, microsecond=0)
    events = get_events(db, user_id, day_start, day_end)
    events.sort(key=lambda e: _utc(e.start_time))
    slots: list[tuple[datetime, datetime]] = []
    cursor = day_start
    for e in events:
        e_start, e_end = _utc(e.start_time), _utc(e.end_time)
        if e_start > cursor:
            gap = e_start - cursor
            if gap >= timedelta(minutes=min_minutes):
                slots.append((cursor, min(e_start, day_end)))
        cursor = max(cursor, e_end)
    if day_end - cursor >= timedelta(minutes=min_minutes):
        slots.append((cursor, day_end))
    return slots
