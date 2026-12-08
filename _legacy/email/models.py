from datetime import datetime
from enum import Enum
import uuid

from sqlalchemy import Column, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import relationship

from app.database import Base


class EmailDraftStatus(str, Enum):
    DRAFT = "draft"
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    SENT = "sent"
    FAILED = "failed"


class EmailMessage(Base):
    __tablename__ = "email_messages"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    thread_id = Column(String, index=True, nullable=False)
    sender = Column(String(255), nullable=False)
    recipients = Column(Text, nullable=False)
    subject = Column(String(500), nullable=False)
    body = Column(Text, nullable=False)
    received_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    drafts = relationship("EmailDraft", back_populates="source_message")


class EmailDraft(Base):
    __tablename__ = "email_drafts"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    source_message_id = Column(String, ForeignKey("email_messages.id"), nullable=True)
    thread_id = Column(String, index=True, nullable=True)
    to_addresses = Column(Text, nullable=False)
    cc_addresses = Column(Text, nullable=True)
    subject = Column(String(500), nullable=False)
    body = Column(Text, nullable=False)
    tone = Column(String(64), default="concise_professional", nullable=False)
    status = Column(String(32), default=EmailDraftStatus.DRAFT.value, index=True, nullable=False)
    approval_request_id = Column(String, nullable=True, index=True)
    provider_message_id = Column(String(255), nullable=True)
    last_error = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    sent_at = Column(DateTime, nullable=True)

    source_message = relationship("EmailMessage", back_populates="drafts")
