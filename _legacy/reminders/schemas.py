from datetime import datetime, timezone
from enum import Enum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class APIModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True, from_attributes=True)


class ReminderStatus(str, Enum):
    pending = "pending"
    completed = "completed"
    dismissed = "dismissed"


class ReminderCreateRequest(APIModel):
    title: str = Field(min_length=1, max_length=200)
    due_at: datetime = Field(alias="dueAt")
    related_task_id: UUID | None = Field(default=None, alias="relatedTaskId")

    @field_validator("due_at")
    @classmethod
    def convert_due_at_to_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("dueAt must include a timezone")
        return value.astimezone(timezone.utc)


class ReminderResponse(APIModel):
    id: UUID
    title: str
    due_at: datetime = Field(alias="dueAt")
    related_task_id: UUID | None = Field(default=None, alias="relatedTaskId")
    status: ReminderStatus


class ReminderListQuery(APIModel):
    status: ReminderStatus | None = None
    limit: int = Field(default=20, ge=1, le=100)
    cursor: str | None = None


class ReminderListResponse(APIModel):
    items: list[ReminderResponse]
    next_cursor: str | None = Field(default=None, alias="nextCursor")

class ReminderNotificationStage(str, Enum):
    BEFORE_DUE = "before_due"
    DUE = "due"
    OVERDUE = "overdue"


class ReminderNotification(APIModel):
    id: UUID
    reminder_id: UUID = Field(alias="reminderId")
    title: str
    due_at: datetime = Field(alias="dueAt")
    stage: ReminderNotificationStage
    notified_at: datetime = Field(alias="notifiedAt")