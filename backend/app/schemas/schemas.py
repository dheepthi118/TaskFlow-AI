"""Pydantic request/response schemas."""
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

Priority = Literal["high", "medium", "low"]
TaskStatus = Literal["pending", "in_progress", "completed"]


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- Auth ----------
class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(default="", max_length=120)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(ORMModel):
    id: int
    email: EmailStr
    full_name: str
    created_at: datetime


class ProfileUpdate(BaseModel):
    full_name: str | None = None
    password: str | None = Field(default=None, min_length=8)


# ---------- Tasks ----------
class SubtaskIn(BaseModel):
    title: str = Field(max_length=300)
    done: bool = False


class SubtaskOut(ORMModel):
    id: int
    title: str
    done: bool


class TaskIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    description: str = ""
    category: str = "General"
    priority: Priority = "medium"
    estimated_minutes: int = Field(default=60, ge=5, le=24 * 60)
    deadline: datetime | None = None
    status: TaskStatus = "pending"
    subtasks: list[SubtaskIn] = []


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    description: str | None = None
    category: str | None = None
    priority: Priority | None = None
    estimated_minutes: int | None = Field(default=None, ge=5, le=24 * 60)
    deadline: datetime | None = None
    status: TaskStatus | None = None
    subtasks: list[SubtaskIn] | None = None


class TaskOut(ORMModel):
    id: int
    title: str
    description: str
    category: str
    priority: str
    status: str
    estimated_minutes: int
    deadline: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime
    subtasks: list[SubtaskOut] = []


# ---------- Calendar ----------
class EventIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    description: str = ""
    event_type: str = "personal"
    start_time: datetime
    end_time: datetime
    source: str = "local"


class EventUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    event_type: str | None = None
    start_time: datetime | None = None
    end_time: datetime | None = None


class EventOut(ORMModel):
    id: int
    title: str
    description: str
    event_type: str
    start_time: datetime
    end_time: datetime
    source: str
    created_at: datetime
    updated_at: datetime


class ConflictOut(BaseModel):
    event_id: int
    title: str
    start_time: datetime
    end_time: datetime


class EventCreateResult(BaseModel):
    event: EventOut | None = None
    conflicts: list[ConflictOut] = []
    message: str = ""


# ---------- Planner ----------
class PlanBlock(BaseModel):
    start: str
    end: str
    title: str
    block_type: str  # study | work | break | meeting | personal
    task_id: int | None = None
    reason: str = ""


class DailyPlan(BaseModel):
    date: str
    blocks: list[PlanBlock]
    unscheduled: list[dict] = []
    notes: list[str] = []


# ---------- Email ----------
class EmailDraftIn(BaseModel):
    subject: str = ""
    to: str = ""
    body: str = Field(min_length=1)
    tone: str = "professional"


class EmailDraftUpdate(BaseModel):
    subject: str | None = None
    to: str | None = None
    body: str | None = None
    tone: str | None = None
    status: str | None = None


class EmailDraftOut(ORMModel):
    id: int
    subject: str
    to: str
    body: str
    tone: str
    status: str
    created_at: datetime
    updated_at: datetime


class EmailGenerateIn(BaseModel):
    purpose: Literal["internship", "meeting_request", "follow_up", "reply", "custom"]
    recipient: str = ""
    key_points: str = ""
    tone: str = "professional"
    context: str = ""


# ---------- Notes ----------
class DocumentSummary(BaseModel):
    overview: str
    summary: str
    important_points: list[str]
    key_takeaways: list[str]
    action_items: list[str]
    deadlines: list[str]


class NoteIn(BaseModel):
    title: str = "Untitled note"
    content: str = Field(min_length=1)
    summary: str | None = None
    key_points: list[str] | None = None


class NoteUpdate(BaseModel):
    title: str | None = None
    content: str | None = None


class NoteOut(ORMModel):
    id: int
    title: str
    content: str
    summary: str | None
    key_points: list | None
    created_at: datetime
    updated_at: datetime
    is_pdf: bool = False
    document_filename: str | None = None
    document_size_bytes: int | None = None
    document_summary: DocumentSummary | None = None


class DocumentQuestionIn(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


class DocumentEvidence(BaseModel):
    page: int
    quote: str


class DocumentAnswerOut(BaseModel):
    answer: str
    not_found: bool
    evidence: list[DocumentEvidence]


class SummaryOut(BaseModel):
    summary: str
    key_points: list[str]
    action_items: list[str]
    action_item_count: int


# ---------- Reminders ----------
class ReminderIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    message: str = ""
    kind: str = "custom"
    remind_at: datetime


class ReminderOut(ORMModel):
    id: int
    title: str
    message: str
    kind: str
    remind_at: datetime
    delivered: bool
    created_at: datetime

    @field_validator("remind_at", "created_at", mode="before")
    @classmethod
    def _ensure_utc(cls, v: datetime) -> datetime:
        """SQLite stores naive datetimes. Stamp UTC so the JSON serialiser
        emits a Z-suffixed ISO string that browsers parse correctly."""
        if isinstance(v, datetime) and v.tzinfo is None:
            return v.replace(tzinfo=timezone.utc)
        return v


# ---------- Preferences ----------
class PreferencesIn(BaseModel):
    work_start: str = "09:00"
    work_end: str = "18:00"
    preferred_meeting_minutes: int = Field(default=30, ge=5, le=240)
    break_minutes: int = Field(default=15, ge=5, le=60)
    max_focus_block_minutes: int = Field(default=90, ge=15, le=240)
    morning_person: bool = True
    study_goal_minutes_per_day: int = Field(default=120, ge=0, le=600)
    weekend_study: bool = False
    notes: str = ""


class PreferencesOut(ORMModel):
    work_start: str
    work_end: str
    preferred_meeting_minutes: int
    break_minutes: int
    max_focus_block_minutes: int
    morning_person: bool
    study_goal_minutes_per_day: int
    weekend_study: bool
    notes: str
    updated_at: datetime


# ---------- AI chat ----------
class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: int | None = None


class ToolCallRecord(BaseModel):
    tool: str
    args: dict
    result: Any


class ChatOut(BaseModel):
    conversation_id: int
    reply: str
    tool_calls: list[ToolCallRecord] = []
    approval: dict | None = None
    intent: str = ""
    mode: str = "mock"  # llm provider used


class ApprovalOut(ORMModel):
    id: int
    action_type: str
    tool_name: str
    description: str
    payload: dict
    status: str
    result: dict | None
    created_at: datetime
    resolved_at: datetime | None


class ApprovalActionIn(BaseModel):
    edited_payload: dict | None = None


class MessageOut(ORMModel):
    id: int
    role: str
    content: str
    tool_name: str | None
    tool_payload: Any = None
    created_at: datetime


class ConversationOut(ORMModel):
    id: int
    title: str
    created_at: datetime
    updated_at: datetime


# ---------- Dashboard ----------
class DashboardOut(BaseModel):
    total_tasks: int
    completed_tasks: int
    pending_tasks: int
    overdue_tasks: int
    today_event_count: int
    completion_by_day: list[dict]
    priority_breakdown: dict
    upcoming_deadlines: list[dict]
    today_events: list[dict]
    recent_activities: list[dict]
    overdue_list: list[dict]


class AnalyticsOut(BaseModel):
    weekly_completion: list[dict]
    priority_breakdown: dict
    category_breakdown: list[dict]
    productivity_trend: list[dict]
