"""Calendar endpoints with conflict detection."""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, log_activity
from app.database.database import get_db
from app.models import CalendarEvent, User
from app.schemas.schemas import (
    ConflictOut, EventCreateResult, EventIn, EventOut, EventUpdate,
)
from app.services import calendar_service

router = APIRouter(prefix="/api/calendar", tags=["calendar"])


@router.get("/events", response_model=list[EventOut])
def list_events(start: datetime | None = None, end: datetime | None = None,
                user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    events = calendar_service.get_events(db, user.id, start, end)
    return [EventOut.model_validate(e) for e in events]


@router.post("/events", response_model=EventCreateResult, status_code=201)
def create_event(payload: EventIn, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    if payload.start_time >= payload.end_time:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Start must be before end")
    conflicts = calendar_service.find_conflicts(db, user.id, payload.start_time, payload.end_time)
    if conflicts:
        return EventCreateResult(
            event=None,
            conflicts=[ConflictOut(
                event_id=c.id, title=c.title, start_time=c.start_time, end_time=c.end_time)
                for c in conflicts],
            message="Scheduling conflict detected; event not created.",
        )
    event = calendar_service.create_event(
        db, user.id, title=payload.title, description=payload.description,
        event_type=payload.event_type, start_time=payload.start_time,
        end_time=payload.end_time, source=payload.source)
    log_activity(db, user.id, "user", "create_event", event.title)
    return EventCreateResult(event=EventOut.model_validate(event), message="Event created.")


@router.put("/events/{event_id}", response_model=EventOut)
def update_event(event_id: int, payload: EventUpdate,
                 user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    updates = payload.model_dump(exclude_unset=True)
    new_start = updates.get("start_time")
    new_end = updates.get("end_time")
    current = db.get(CalendarEvent, event_id)
    if not current or current.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Event not found")
    start = new_start or current.start_time
    end = new_end or current.end_time
    if start >= end:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Start must be before end")
    conflicts = calendar_service.find_conflicts(db, user.id, start, end, exclude_id=event_id)
    if conflicts:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={"message": "Conflict with existing event",
                    "conflicts": [{"event_id": c.id, "title": c.title} for c in conflicts]})
    event = calendar_service.update_event(db, user.id, event_id, updates)
    log_activity(db, user.id, "user", "update_event", event.title)
    return EventOut.model_validate(event)


@router.delete("/events/{event_id}", status_code=204)
def delete_event(event_id: int, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    if not calendar_service.delete_event(db, user.id, event_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Event not found")
    log_activity(db, user.id, "user", "delete_event", f"id={event_id}")
    return None


@router.get("/conflicts", response_model=list[ConflictOut])
def check_conflicts(start: datetime = Query(...), end: datetime = Query(...),
                    user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conflicts = calendar_service.find_conflicts(db, user.id, start, end)
    return [ConflictOut(event_id=c.id, title=c.title, start_time=c.start_time,
                        end_time=c.end_time) for c in conflicts]
