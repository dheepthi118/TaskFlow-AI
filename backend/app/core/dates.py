"""Datetime helpers: SQLite returns naive datetimes, so normalise on read."""
from datetime import datetime, timezone


def as_utc(d: datetime | None) -> datetime | None:
    if d is None:
        return None
    if d.tzinfo is None:
        return d.replace(tzinfo=timezone.utc)
    return d


def now_utc() -> datetime:
    return datetime.now(timezone.utc)
