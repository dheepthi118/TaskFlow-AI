"""Email draft endpoints. Sending is always approval-gated and mock-only."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, log_activity
from app.database.database import get_db
from app.models import EmailDraft, PendingApproval, User
from app.schemas.schemas import EmailDraftIn, EmailDraftOut, EmailDraftUpdate, EmailGenerateIn
from app.services import email_service

router = APIRouter(prefix="/api/emails", tags=["emails"])


@router.get("", response_model=list[EmailDraftOut])
def list_drafts(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return list(db.scalars(select(EmailDraft).where(EmailDraft.user_id == user.id)
                           .order_by(EmailDraft.updated_at.desc())))


@router.post("/draft", response_model=EmailDraftOut, status_code=201)
def generate_draft(payload: EmailGenerateIn, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    generated = email_service.generate_draft(
        payload.purpose, payload.recipient, payload.key_points,
        payload.tone, payload.context, user.full_name)
    draft = EmailDraft(user_id=user.id, **generated, to=payload.recipient, tone=payload.tone)
    db.add(draft)
    db.commit()
    db.refresh(draft)
    log_activity(db, user.id, "user", "create_email_draft", draft.subject)
    return EmailDraftOut.model_validate(draft)


@router.post("", response_model=EmailDraftOut, status_code=201)
def create_draft(payload: EmailDraftIn, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    draft = EmailDraft(user_id=user.id, **payload.model_dump())
    db.add(draft)
    db.commit()
    db.refresh(draft)
    return EmailDraftOut.model_validate(draft)


@router.put("/{draft_id}", response_model=EmailDraftOut)
def update_draft(draft_id: int, payload: EmailDraftUpdate,
                 user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    draft = db.scalar(select(EmailDraft).where(
        EmailDraft.id == draft_id, EmailDraft.user_id == user.id))
    if not draft:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Draft not found")
    updates = payload.model_dump(exclude_unset=True)
    for key, value in updates.items():
        setattr(draft, key, value)
    db.commit()
    db.refresh(draft)
    return EmailDraftOut.model_validate(draft)


@router.delete("/{draft_id}", status_code=204)
def delete_draft(draft_id: int, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    draft = db.scalar(select(EmailDraft).where(
        EmailDraft.id == draft_id, EmailDraft.user_id == user.id))
    if not draft:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Draft not found")
    db.delete(draft)
    db.commit()
    return None


@router.post("/{draft_id}/send", status_code=202)
def request_send(draft_id: int, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    """Request sending: creates a pending approval. Nothing is ever sent without it."""
    draft = db.scalar(select(EmailDraft).where(
        EmailDraft.id == draft_id, EmailDraft.user_id == user.id))
    if not draft:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Draft not found")

    # Guard 1: already sent — refuse silently to prevent duplicate delivery.
    if draft.status == "sent":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"This draft has already been sent to {draft.to or '(unknown)'}. "
            "It cannot be sent again."
        )

    # Guard 2: a pending approval already exists for this draft — reuse it.
    existing = db.scalar(
        select(PendingApproval).where(
            PendingApproval.user_id == user.id,
            PendingApproval.action_type == "send_email",
            PendingApproval.status == "pending",
        ).order_by(PendingApproval.created_at.desc())
    )
    # Filter to same draft_id in Python (JSON field comparison varies by DB)
    if existing and existing.payload.get("draft_id") == draft_id:
        return {
            "pending_approval_id": existing.id,
            "message": (
                "A send-approval for this draft is already pending. "
                "Review and approve it in the AI Assistant's approvals panel."
            ),
        }

    approval = PendingApproval(
        user_id=user.id, action_type="send_email", tool_name="send_email",
        description=f"Send email '{draft.subject or '(no subject)'}' to {draft.to or '(no recipient)'}",
        payload={"draft_id": draft_id, "subject": draft.subject, "to": draft.to},
    )
    db.add(approval)
    db.commit()
    db.refresh(approval)
    return {
        "pending_approval_id": approval.id,
        "message": "Send request created. Review and approve it in the AI Assistant's approvals panel.",
    }
