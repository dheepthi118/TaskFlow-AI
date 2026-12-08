"""Daily planner endpoints."""
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.database import get_db
from app.models import User
from app.services import planner_service

router = APIRouter(prefix="/api/planner", tags=["planner"])


@router.post("/generate")
def generate_plan(day: date | None = Query(None, alias="date"),
                  user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return planner_service.generate_plan(db, user.id, day)


@router.get("/today")
def today_plan(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return planner_service.generate_plan(db, user.id)
