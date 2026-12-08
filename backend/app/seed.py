"""Seed the database with a demo user and realistic synthetic data.

Demo credentials: demo@taskflow.ai / Demo1234!
All data is synthetic; no real personal data is used anywhere.
"""
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.core.security import hash_password
from app.database.database import SessionLocal
from app.models import (
    ActivityLog, CalendarEvent, EmailDraft, Note, Reminder, Task, User, UserPreference,
)

logger = logging.getLogger("taskflow.seed")

DEMO_EMAIL = "demo@taskflow.ai"
DEMO_PASSWORD = "Demo1234!"


def seed_if_empty() -> None:
    db = SessionLocal()
    try:
        existing = db.scalar(select(User).where(User.email == DEMO_EMAIL))
        if existing:
            return
        now = datetime.now(timezone.utc)
        user = User(
            email=DEMO_EMAIL, full_name="Demo Student",
            hashed_password=hash_password(DEMO_PASSWORD),
        )
        db.add(user)
        db.flush()

        db.add(UserPreference(
            user_id=user.id, work_start="08:00", work_end="20:00",
            preferred_meeting_minutes=30, break_minutes=15,
            max_focus_block_minutes=90, morning_person=True,
            study_goal_minutes_per_day=180, weekend_study=False,
            notes="Prefers deep work in the morning; no work on weekends.",
        ))

        def day(offset: int, hour: int, minute: int = 0) -> datetime:
            return (now + timedelta(days=offset)).replace(
                hour=hour, minute=minute, second=0, microsecond=0)

        tasks = [
            Task(user_id=user.id, title="Finish Machine Learning assignment",
                 description="Complete the classifier notebook and write conclusions.",
                 category="Study", priority="high", estimated_minutes=120,
                 deadline=day(1, 23, 59), status="in_progress"),
            Task(user_id=user.id, title="Prepare DBMS presentation",
                 description="Slides on normalisation with examples.",
                 category="Study", priority="medium", estimated_minutes=90,
                 deadline=day(3, 17)),
            Task(user_id=user.id, title="Submit internship application",
                 description="Send resume and cover letter to Acme Corp.",
                 category="Career", priority="high", estimated_minutes=45,
                 deadline=day(2, 12)),
            Task(user_id=user.id, title="Read chapter 4 - Operating Systems",
                 category="Study", priority="low", estimated_minutes=60,
                 deadline=day(6, 20)),
            Task(user_id=user.id, title="Weekly shopping",
                 category="Personal", priority="low", estimated_minutes=40,
                 deadline=day(1, 18)),
            Task(user_id=user.id, title="Submit English essay draft",
                 category="Study", priority="medium", estimated_minutes=60,
                 deadline=now - timedelta(days=1), status="pending"),
            Task(user_id=user.id, title="Set up project repository",
                 category="Work", priority="medium", estimated_minutes=30,
                 deadline=day(-2, 12), status="completed",
                 completed_at=now - timedelta(days=2, hours=3)),
            Task(user_id=user.id, title="Buy gift for Sam",
                 category="Personal", priority="low", estimated_minutes=30,
                 deadline=day(-3, 15), status="completed",
                 completed_at=now - timedelta(days=3)),
        ]
        db.add_all(tasks)

        events = [
            CalendarEvent(user_id=user.id, title="ML lecture",
                          description="Room B204, bring notebook", event_type="study",
                          start_time=day(0, 10), end_time=day(0, 12), source="mock"),
            CalendarEvent(user_id=user.id, title="Project group meeting",
                          description="Sprint planning with the team", event_type="meeting",
                          start_time=day(0, 15), end_time=day(0, 16), source="mock"),
            CalendarEvent(user_id=user.id, title="Dentist appointment",
                          event_type="personal", start_time=day(1, 11),
                          end_time=day(1, 12), source="mock"),
            CalendarEvent(user_id=user.id, title="Guest lecture: AI agents",
                          event_type="study", start_time=day(2, 14),
                          end_time=day(2, 16), source="mock"),
            CalendarEvent(user_id=user.id, title="Gym session",
                          event_type="personal", start_time=day(3, 7),
                          end_time=day(3, 8), source="mock"),
            CalendarEvent(user_id=user.id, title="Career fair",
                          event_type="personal", start_time=day(4, 13),
                          end_time=day(4, 17), source="mock"),
            CalendarEvent(user_id=user.id, title="Python practice",
                          event_type="study", start_time=day(-1, 16),
                          end_time=day(-1, 18), source="mock"),
        ]
        db.add_all(events)

        db.add(EmailDraft(
            user_id=user.id, subject="Application for Software Engineering Internship",
            to="careers@acmecorp.example",
            body=("Dear Hiring Manager,\n\nI am writing to express my interest in a software "
                  "engineering internship at Acme Corp. I am currently studying and have hands-on "
                  "experience with modern web technologies, databases, and AI-assisted development "
                  "workflows.\n\nI would welcome the chance to discuss how I can contribute to your "
                  "team. My resume is attached, and I am available for an interview at your "
                  "convenience.\n\nThank you for your time and consideration.\n\nSincerely,\nDemo Student"),
            tone="professional", status="draft",
        ))

        db.add(Note(
            user_id=user.id, title="Sprint 7 planning - meeting notes",
            content=(
                "Sprint 7 planning, 30 minutes.\n"
                "Attendees: Priya, Marco, Alex, Demo Student.\n"
                "- We decided to move the release to the 15th because the API migration is not finished.\n"
                "- Priya will prepare the migration rollback plan by Friday.\n"
                "- Marco agreed to review the new auth flow by Wednesday.\n"
                "- Deadline: QA must start by the 10th.\n"
                "- Action: Alex to update the roadmap document with the new dates.\n"
                "- We must notify stakeholders about the release change.\n"
                "Next sync on Thursday 10:00."
            ),
        ))

        db.add(Reminder(
            user_id=user.id, title="Internship application deadline",
            message="Acme Corp application closes tomorrow at noon.",
            kind="deadline", remind_at=now + timedelta(hours=20),
        ))
        db.add(Reminder(
            user_id=user.id, title="Project group meeting",
            message="Sprint planning with the team today at 15:00.",
            kind="meeting", remind_at=now + timedelta(hours=2),
        ))

        db.add(ActivityLog(user_id=user.id, actor="system", action="seed",
                           detail="Seeded demo account with synthetic data"))
        db.commit()
        logger.info("Seeded demo user %s", DEMO_EMAIL)
    except Exception:
        db.rollback()
        logger.exception("Seeding failed")
    finally:
        db.close()
