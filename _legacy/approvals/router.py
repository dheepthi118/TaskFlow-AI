"""Approval request API routes."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, status

from app.approvals.schemas import (
    ApprovalCreateRequest,
    ApprovalDecisionRequest,
    ApprovalRequestResponse,
)
from app.approvals.service import (
    create_approval,
    decide_approval,
    get_approval,
)

router = APIRouter(prefix="/approvals", tags=["approvals"])


@router.post(
    "",
    response_model=ApprovalRequestResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_approval_route(request: ApprovalCreateRequest):
    try:
        return create_approval(request)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{approval_id}", response_model=ApprovalRequestResponse)
def get_approval_route(approval_id: UUID):
    try:
        return get_approval(approval_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{approval_id}/decision", response_model=ApprovalRequestResponse)
def decide_approval_route(
    approval_id: UUID,
    request: ApprovalDecisionRequest,
):
    try:
        return decide_approval(approval_id, request)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc