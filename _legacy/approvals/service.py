"""Approval request and decision service."""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select

from app.approvals.models import ApprovalRequest
from app.approvals.schemas import (
    ApprovalCreateRequest,
    ApprovalDecision,
    ApprovalDecisionRequest,
    ApprovalRequestResponse,
)
from app.database import get_session


def _open_session():
    """Get a session from the shared database dependency."""
    return next(get_session())


def create_approval(
    request: ApprovalCreateRequest,
) -> ApprovalRequestResponse:
    """Store an immutable proposal as pending approval."""
    session = _open_session()
    try:
        approval = ApprovalRequest(
            action_type=request.action_type,
            proposal=request.proposal,
            status="pending",
            expires_at=request.expires_at,
        )
        session.add(approval)
        session.commit()
        session.refresh(approval)
        return ApprovalRequestResponse.model_validate(approval)
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_approval(approval_id: UUID) -> ApprovalRequestResponse:
    """Return an approval request and its lifecycle state."""
    session = _open_session()
    try:
        approval = session.scalar(
            select(ApprovalRequest).where(ApprovalRequest.id == approval_id)
        )
        if approval is None:
            raise LookupError("Approval request was not found.")
        return ApprovalRequestResponse.model_validate(approval)
    finally:
        session.close()


def decide_approval(
    approval_id: UUID,
    request: ApprovalDecisionRequest,
) -> ApprovalRequestResponse:
    """Record one explicit decision for a pending request."""
    session = _open_session()
    try:
        approval = session.scalar(
            select(ApprovalRequest).where(ApprovalRequest.id == approval_id)
        )
        if approval is None:
            raise LookupError("Approval request was not found.")

        if approval.status != "pending":
            raise ValueError("Only pending approvals can be decided.")

        now = datetime.now(timezone.utc)
        if approval.expires_at is not None and approval.expires_at <= now:
            approval.status = "expired"
            session.commit()
            raise ValueError("This approval request has expired.")

        if request.decision == ApprovalDecision.APPROVE:
            approval.status = "approved"
        else:
            approval.status = "rejected"

        approval.decision_note = request.decision_note
        approval.decided_at = now

        session.commit()
        session.refresh(approval)
        return ApprovalRequestResponse.model_validate(approval)
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()