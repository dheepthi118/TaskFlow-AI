from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.dependencies import get_db
from app.email.models import EmailDraftStatus
from app.email.schemas import (
    DraftGenerateRequest,
    DraftUpdateRequest,
    EmailDraftResponse,
    EmailMessageCreate,
    EmailMessageResponse,
    RequestSendApprovalResponse,
    SendEmailResult,
)
from app.email.service import EmailService

router = APIRouter(prefix="/emails", tags=["emails"])


@router.post("/messages", response_model=EmailMessageResponse, status_code=201)
def ingest_message(payload: EmailMessageCreate, db: Session = Depends(get_db)):
    return EmailService(db).create_incoming_message(payload)


@router.get("/messages", response_model=List[EmailMessageResponse])
def list_messages(limit: int = Query(default=20, ge=1, le=100), db: Session = Depends(get_db)):
    return EmailService(db).list_messages(limit=limit)


@router.post("/drafts/generate", response_model=EmailDraftResponse, status_code=201)
def generate_email_draft(payload: DraftGenerateRequest, db: Session = Depends(get_db)):
    return EmailService(db).generate_draft(payload)


@router.get("/drafts", response_model=List[EmailDraftResponse])
def list_email_drafts(
    status: Optional[EmailDraftStatus] = None,
    db: Session = Depends(get_db),
):
    return EmailService(db).list_drafts(status=status)


@router.get("/drafts/{draft_id}", response_model=EmailDraftResponse)
def get_email_draft(draft_id: str, db: Session = Depends(get_db)):
    draft = EmailService(db).get_draft(draft_id)
    if not draft:
        raise HTTPException(status_code=404, detail="Email draft not found")
    return draft


@router.patch("/drafts/{draft_id}", response_model=EmailDraftResponse)
def update_email_draft(draft_id: str, payload: DraftUpdateRequest, db: Session = Depends(get_db)):
    draft = EmailService(db).update_draft(draft_id, payload)
    if not draft:
        raise HTTPException(status_code=404, detail="Email draft not found")
    return draft


@router.post("/drafts/{draft_id}/request-approval", response_model=RequestSendApprovalResponse)
def request_draft_approval(draft_id: str, db: Session = Depends(get_db)):
    res = EmailService(db).request_send_approval(draft_id)
    if not res:
        raise HTTPException(status_code=404, detail="Email draft not found")
    return res


@router.post("/drafts/{draft_id}/approve", response_model=EmailDraftResponse)
def approve_draft_directly(draft_id: str, db: Session = Depends(get_db)):
    draft = EmailService(db).mark_approval_decision(draft_id, approved=True)
    if not draft:
        raise HTTPException(status_code=404, detail="Email draft not found")
    return draft


@router.post("/drafts/{draft_id}/reject", response_model=EmailDraftResponse)
def reject_draft_directly(draft_id: str, db: Session = Depends(get_db)):
    draft = EmailService(db).mark_approval_decision(draft_id, approved=False)
    if not draft:
        raise HTTPException(status_code=404, detail="Email draft not found")
    return draft


@router.post("/drafts/{draft_id}/send", response_model=SendEmailResult)
def send_email_draft(
    draft_id: str,
    mock: Optional[bool] = Query(default=None),
    db: Session = Depends(get_db),
):
    result = EmailService(db).send_draft(draft_id, force_mock=mock)
    if result.provider == "none" and result.status == EmailDraftStatus.FAILED:
        raise HTTPException(status_code=404, detail=result.detail)
    return result
