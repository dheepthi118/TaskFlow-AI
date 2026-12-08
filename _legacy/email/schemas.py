from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator

from app.email.models import EmailDraftStatus


def _validate_email_list(values: Optional[List[str]]) -> Optional[List[str]]:
    if values is None:
        return None
    cleaned: List[str] = []
    for addr in values:
        item = addr.strip()
        if "@" not in item or "." not in item.split("@")[-1]:
            raise ValueError(f"Invalid email address: {addr}")
        cleaned.append(item)
    return cleaned


class EmailMessageCreate(BaseModel):
    thread_id: str
    sender: str
    recipients: List[str]
    subject: str
    body: str


class EmailMessageResponse(BaseModel):
    id: str
    thread_id: str
    sender: str
    recipients: List[str]
    subject: str
    body: str
    received_at: datetime

    model_config = {"from_attributes": True}


class DraftGenerateRequest(BaseModel):
    to: List[str] = Field(..., min_length=1)
    cc: Optional[List[str]] = None
    subject: str = Field(..., min_length=1, max_length=500)
    intent_or_context: str = Field(..., min_length=3)
    source_message_id: Optional[str] = None
    thread_id: Optional[str] = None
    tone: str = Field(default="concise_professional", max_length=64)
    user_preferences: Optional[dict] = None

    @field_validator("to", "cc")
    @classmethod
    def check_emails(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        return _validate_email_list(v)


class DraftUpdateRequest(BaseModel):
    to: Optional[List[str]] = None
    cc: Optional[List[str]] = None
    subject: Optional[str] = Field(default=None, min_length=1, max_length=500)
    body: Optional[str] = Field(default=None, min_length=1)
    tone: Optional[str] = Field(default=None, max_length=64)

    @field_validator("to", "cc")
    @classmethod
    def check_emails(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        return _validate_email_list(v)


class EmailDraftResponse(BaseModel):
    id: str
    source_message_id: Optional[str]
    thread_id: Optional[str]
    to: List[str]
    cc: List[str]
    subject: str
    body: str
    tone: str
    status: EmailDraftStatus
    approval_request_id: Optional[str]
    provider_message_id: Optional[str]
    last_error: Optional[str]
    created_at: datetime
    updated_at: datetime
    sent_at: Optional[datetime]


class RequestSendApprovalResponse(BaseModel):
    draft_id: str
    approval_request_id: str
    status: EmailDraftStatus
    message: str


class SendEmailResult(BaseModel):
    draft_id: str
    status: EmailDraftStatus
    provider: str
    provider_message_id: Optional[str] = None
    sent_at: Optional[datetime] = None
    detail: str
