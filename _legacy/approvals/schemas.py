"""Approval request and response schemas."""

from datetime import datetime
from enum import Enum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class APIModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True, from_attributes=True)


class ApprovalStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    APPLIED = "applied"
    EXPIRED = "expired"


class ApprovalDecision(str, Enum):
    APPROVE = "approve"
    REJECT = "reject"


class ApprovalCreateRequest(APIModel):
    action_type: str = Field(alias="actionType", min_length=1, max_length=50)
    proposal: dict[str, Any]
    expires_at: datetime | None = Field(default=None, alias="expiresAt")


class ApprovalDecisionRequest(APIModel):
    decision: ApprovalDecision
    decision_note: str | None = Field(default=None, alias="decisionNote")


class ApprovalRequestResponse(APIModel):
    id: UUID
    action_type: str = Field(alias="actionType")
    proposal: dict[str, Any]
    status: ApprovalStatus
    decision_note: str | None = Field(default=None, alias="decisionNote")
    created_at: datetime = Field(alias="createdAt")
    expires_at: datetime | None = Field(default=None, alias="expiresAt")
    decided_at: datetime | None = Field(default=None, alias="decidedAt")
    applied_at: datetime | None = Field(default=None, alias="appliedAt")