from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class NoteCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    content: str = Field(..., min_length=1)
    tags: List[str] = Field(default_factory=list)


class NoteUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    content: Optional[str] = Field(default=None, min_length=1)
    tags: Optional[List[str]] = None


class NoteSummaryRequest(BaseModel):
    max_bullet_points: int = Field(default=5, ge=1, le=12)
    extract_action_items: bool = True


class NoteResponse(BaseModel):
    id: str
    title: str
    content: str
    tags: List[str]
    summary: Optional[str]
    key_points: List[str]
    action_items: List[str]
    summarized_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime
