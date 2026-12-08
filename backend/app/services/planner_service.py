"""AI Daily Planner.

Retrieves pending tasks, user availability (preferences), and existing
calendar events, then packs study/work sessions into free time slots in
priority order, inserting breaks. Never produces overlapping blocks.
"""
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dates import as_utc
from app.models import UserPreference
from app.services import calendar_service, task_service

PRIORITY_WEIGHT = {"high": 0, "medium": 1, "low": 2}


def _fmt(dt: datetime) -> str:
    return dt.strftime("%H:%M")


def generate_plan(db: Session, user_id: int, day: date | None = None) -> dict:
    day = day or datetime.now(timezone.utc).date()
    day_dt = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)

    prefs = db.scalar(
        select(UserPreference).where(UserPreference.user_id == user_id)
    )
    work_start = _parse_hhmm(prefs.work_start if prefs else "09:00", 9)
    work_end = _parse_hhmm(prefs.work_end if prefs else "18:00", 18)
    break_minutes = prefs.break_minutes if prefs else 15
    max_block = prefs.max_focus_block_minutes if prefs else 90

    # Existing events for the day become fixed blocks.
    events = calendar_service.get_events(
        db, user_id,
        day_dt.replace(hour=0, minute=0),
        day_dt.replace(hour=23, minute=59, second=59),
    )
    fixed = sorted(
        [
            {
                "start": e.start_time if isinstance(e.start_time, datetime) else e.start_time,
                "end": e.end_time,
                "title": e.title,
                "block_type": e.event_type if e.event_type in ("meeting", "personal", "break", "study", "work") else "personal",
                "task_id": None,
                "reason": "Existing calendar event",
            }
            for e in events
            if _to_utc(e.start_time).date() == day or _to_utc(e.start_time).date() == day_dt.date()
        ],
        key=lambda b: b["start"],
    )
    # normalise to utc
    for b in fixed:
        b["start"] = _to_utc(b["start"])
        b["end"] = _to_utc(b["end"])

    day_window_start = day_dt.replace(hour=work_start.hour, minute=work_start.minute)
    day_window_end = day_dt.replace(hour=work_end.hour, minute=work_end.minute)

    # Sort pending tasks by priority then deadline.
    tasks = task_service.get_tasks(db, user_id, status="pending")
    now = datetime.now(timezone.utc)

    def task_rank(t):
        deadline = as_utc(t.deadline) or datetime.max.replace(tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
        overdue = 1 if (t.deadline and (as_utc(t.deadline) or now) < now) else 0
        return (-overdue, PRIORITY_WEIGHT.get(t.priority, 1), deadline)

    tasks = sorted(tasks, key=task_rank)

    blocks = list(fixed)
    notes: list[str] = []
    unscheduled: list[dict] = []

    busy = [(b["start"], b["end"]) for b in blocks]
    cursor = day_window_start
    work_streak = 0

    def next_free_slot(needed: timedelta, earliest: datetime) -> datetime | None:
        """Find the next start time with a gap of `needed` inside the day window."""
        candidate = max(earliest, day_window_start)
        end_limit = day_window_end
        intervals = sorted(busy)
        for b_start, b_end in intervals:
            if b_end <= candidate:
                continue
            if b_start - candidate >= needed:
                return candidate
            candidate = max(candidate, b_end)
        if end_limit - candidate >= needed:
            return candidate
        return None

    for task in tasks:
        remaining = timedelta(minutes=task.estimated_minutes or 60)
        earliest = day_window_start
        scheduled_chunks = 0
        while remaining > timedelta(0):
            chunk = min(remaining, timedelta(minutes=max_block))
            slot_start = next_free_slot(chunk, earliest)
            if slot_start is None:
                break
            slot_end = slot_start + chunk
            if slot_end > day_window_end:
                break
            blocks.append({
                "start": slot_start,
                "end": slot_end,
                "title": task.title,
                "block_type": "work" if task.category.lower() in ("work", "internship", "job") else "study",
                "task_id": task.id,
                "reason": _task_reason(task),
            })
            busy.append((slot_start, slot_end))
            remaining -= chunk
            earliest = slot_end
            work_streak += chunk.total_seconds() / 60
            scheduled_chunks += 1
            if work_streak >= max_block and remaining > timedelta(0):
                # Insert a break before the next focus block.
                br_start = slot_end
                br_end = br_start + timedelta(minutes=break_minutes)
                if br_end <= day_window_end:
                    blocks.append({
                        "start": br_start, "end": br_end,
                        "title": "Break", "block_type": "break",
                        "task_id": None, "reason": f"{break_minutes}-minute break between focus sessions",
                    })
                    busy.append((br_start, br_end))
                    earliest = br_end
                    work_streak = 0
        if remaining > timedelta(0):
            unscheduled.append({
                "task_id": task.id,
                "title": task.title,
                "unplaced_minutes": int(remaining.total_seconds() // 60),
            })
            if scheduled_chunks:
                notes.append(f"Partially scheduled '{task.title}'; {int(remaining.total_seconds() // 60)} minutes did not fit today.")

    if unscheduled and not any(n.startswith("Could not fully fit") for n in notes):
        notes.append(
            "Could not fully fit " + str(len(unscheduled)) + " task(s) into today's free time. "
            "Consider extending working hours or moving low-priority work."
        )

    blocks.sort(key=lambda b: b["start"])

    def part_of_day(h: int) -> str:
        if h < 12:
            return "morning"
        if h < 17:
            return "afternoon"
        return "evening"

    out_blocks = [
        {
            "start": _fmt(b["start"]),
            "end": _fmt(b["end"]),
            "part": part_of_day(b["start"].hour),
            "title": b["title"],
            "block_type": b["block_type"],
            "task_id": b["task_id"],
            "reason": b["reason"],
        }
        for b in blocks
    ]
    return {
        "date": day.isoformat(),
        "blocks": out_blocks,
        "unscheduled": unscheduled,
        "notes": notes,
    }


def _task_reason(task) -> str:
    bits = [f"priority: {task.priority}"]
    if task.deadline:
        bits.append(f"deadline {task.deadline.strftime('%d %b %H:%M')}")
    return ", ".join(bits)


def _parse_hhmm(value: str, default_hour: int) -> time:
    try:
        h, m = value.split(":")
        return time(int(h), int(m))
    except (ValueError, AttributeError):
        return time(default_hour, 0)


def _to_utc(d: datetime) -> datetime:
    return d.astimezone(timezone.utc) if d.tzinfo else d.replace(tzinfo=timezone.utc)
