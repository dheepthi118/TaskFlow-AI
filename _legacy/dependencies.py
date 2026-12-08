from typing import Generator
from sqlalchemy.orm import Session

from app.database import get_session
from app.email.service import EmailService
from app.notes.service import NotesService


def get_db() -> Generator[Session, None, None]:
    yield from get_session()


def get_email_service(db: Session) -> EmailService:
    return EmailService(db)


def get_notes_service(db: Session) -> NotesService:
    return NotesService(db)
