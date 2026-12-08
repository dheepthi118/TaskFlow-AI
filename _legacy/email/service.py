from datetime import datetime
import json
import os
import re
from typing import List, Optional
import uuid

from sqlalchemy.orm import Session

from app.email.models import EmailDraft, EmailDraftStatus, EmailMessage
from app.email.schemas import (
    DraftGenerateRequest,
    DraftUpdateRequest,
    EmailDraftResponse,
    EmailMessageCreate,
    EmailMessageResponse,
    RequestSendApprovalResponse,
    SendEmailResult,
)

try:
    from app.approvals.service import create_approval_request, get_approval_status  # type: ignore
except ImportError:
    create_approval_request = None
    get_approval_status = None

try:
    from app.agent.llm_service import generate_response  # type: ignore
except ImportError:
    generate_response = None


class EmailService:
    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def _serialize_list(items: Optional[List[str]]) -> str:
        return json.dumps(items or [])

    @staticmethod
    def _deserialize_list(raw: Optional[str]) -> List[str]:
        if not raw:
            return []
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, list) else [str(parsed)]
        except json.JSONDecodeError:
            return [x.strip() for x in raw.split(",") if x.strip()]

    def _to_response(self, draft: EmailDraft) -> EmailDraftResponse:
        return EmailDraftResponse(
            id=draft.id,
            source_message_id=draft.source_message_id,
            thread_id=draft.thread_id,
            to=self._deserialize_list(draft.to_addresses),
            cc=self._deserialize_list(draft.cc_addresses),
            subject=draft.subject,
            body=draft.body,
            tone=draft.tone,
            status=EmailDraftStatus(draft.status),
            approval_request_id=draft.approval_request_id,
            provider_message_id=draft.provider_message_id,
            last_error=draft.last_error,
            created_at=draft.created_at,
            updated_at=draft.updated_at,
            sent_at=draft.sent_at,
        )

    def create_incoming_message(self, payload: EmailMessageCreate) -> EmailMessageResponse:
        msg = EmailMessage(
            thread_id=payload.thread_id,
            sender=payload.sender,
            recipients=self._serialize_list(payload.recipients),
            subject=payload.subject,
            body=payload.body,
        )
        self.db.add(msg)
        self.db.commit()
        self.db.refresh(msg)
        return EmailMessageResponse(
            id=msg.id,
            thread_id=msg.thread_id,
            sender=msg.sender,
            recipients=self._deserialize_list(msg.recipients),
            subject=msg.subject,
            body=msg.body,
            received_at=msg.received_at,
        )

    def list_messages(self, limit: int = 20) -> List[EmailMessageResponse]:
        rows = (
            self.db.query(EmailMessage)
            .order_by(EmailMessage.received_at.desc())
            .limit(limit)
            .all()
        )
        return [
            EmailMessageResponse(
                id=m.id,
                thread_id=m.thread_id,
                sender=m.sender,
                recipients=self._deserialize_list(m.recipients),
                subject=m.subject,
                body=m.body,
                received_at=m.received_at,
            )
            for m in rows
        ]

    def generate_draft(self, req: DraftGenerateRequest) -> EmailDraftResponse:
        source_text = ""
        thread_id = req.thread_id
        if req.source_message_id:
            src = self.db.query(EmailMessage).filter(EmailMessage.id == req.source_message_id).first()
            if src:
                thread_id = thread_id or src.thread_id
                source_text = f"\nOriginal email from {src.sender} ({src.subject}):\n{src.body}\n"

        prefs_note = ""
        if req.user_preferences:
            prefs_note = f"\nUser preferences: {json.dumps(req.user_preferences)}\n"

        prompt = (
            "Write a clear, helpful email draft and return ONLY a JSON object with key \"body\" (string).\n"
            f"Tone: {req.tone}\n"
            f"Recipients: {', '.join(req.to)}\n"
            f"Subject: {req.subject}\n"
            f"{prefs_note}"
            f"{source_text}"
            f"Goal / instructions: {req.intent_or_context}"
        )

        body = ""
        if generate_response is not None:
            try:
                raw = generate_response(prompt)
                cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", (raw or "").strip(), flags=re.DOTALL).strip()
                parsed = json.loads(cleaned)
                if isinstance(parsed, dict) and isinstance(parsed.get("body"), str):
                    body = parsed["body"].strip()
            except Exception:
                body = ""

        if not body:
            sign_off = "Best regards,"
            if req.user_preferences and req.user_preferences.get("sign_off"):
                sign_off = str(req.user_preferences["sign_off"])
            body = f"Hi,\n\nRegarding \"{req.subject}\": {req.intent_or_context}.\n\n{sign_off}"

        subject = req.subject
        if req.source_message_id and not subject.lower().startswith("re:"):
            subject = f"Re: {subject}"

        draft = EmailDraft(
            source_message_id=req.source_message_id,
            thread_id=thread_id,
            to_addresses=self._serialize_list([str(x) for x in req.to]),
            cc_addresses=self._serialize_list([str(x) for x in (req.cc or [])]),
            subject=subject,
            body=body,
            tone=req.tone,
            status=EmailDraftStatus.DRAFT.value,
        )
        self.db.add(draft)
        self.db.commit()
        self.db.refresh(draft)
        return self._to_response(draft)

    def get_draft(self, draft_id: str) -> Optional[EmailDraftResponse]:
        draft = self.db.query(EmailDraft).filter(EmailDraft.id == draft_id).first()
        return self._to_response(draft) if draft else None

    def list_drafts(self, status: Optional[EmailDraftStatus] = None) -> List[EmailDraftResponse]:
        query = self.db.query(EmailDraft)
        if status:
            query = query.filter(EmailDraft.status == status.value)
        drafts = query.order_by(EmailDraft.updated_at.desc()).all()
        return [self._to_response(d) for d in drafts]

    def update_draft(self, draft_id: str, patch: DraftUpdateRequest) -> Optional[EmailDraftResponse]:
        draft = self.db.query(EmailDraft).filter(EmailDraft.id == draft_id).first()
        if not draft:
            return None

        if patch.to is not None:
            draft.to_addresses = self._serialize_list([str(x) for x in patch.to])
        if patch.cc is not None:
            draft.cc_addresses = self._serialize_list([str(x) for x in patch.cc])
        if patch.subject is not None:
            draft.subject = patch.subject
        if patch.body is not None:
            draft.body = patch.body
        if patch.tone is not None:
            draft.tone = patch.tone

        if draft.status in {EmailDraftStatus.REJECTED.value, EmailDraftStatus.PENDING_APPROVAL.value}:
            draft.status = EmailDraftStatus.DRAFT.value
            draft.approval_request_id = None

        draft.updated_at = datetime.utcnow()
        self.db.commit()
        self.db.refresh(draft)
        return self._to_response(draft)

    def request_send_approval(self, draft_id: str) -> Optional[RequestSendApprovalResponse]:
        draft = self.db.query(EmailDraft).filter(EmailDraft.id == draft_id).first()
        if not draft:
            return None

        if draft.status == EmailDraftStatus.SENT.value:
            return RequestSendApprovalResponse(
                draft_id=draft.id,
                approval_request_id=draft.approval_request_id or "",
                status=EmailDraftStatus.SENT,
                message="Draft has already been sent.",
            )

        approval_id = draft.approval_request_id or f"appr_{uuid.uuid4().hex[:12]}"
        if create_approval_request is not None:
            approval_id = create_approval_request(
                db=self.db,
                action_type="send_email",
                resource_id=draft.id,
                summary=f"Send email to {', '.join(self._deserialize_list(draft.to_addresses))} — '{draft.subject}'",
                payload={
                    "draft_id": draft.id,
                    "to": self._deserialize_list(draft.to_addresses),
                    "subject": draft.subject,
                    "body_preview": draft.body[:240],
                },
            )

        draft.approval_request_id = approval_id
        draft.status = EmailDraftStatus.PENDING_APPROVAL.value
        draft.updated_at = datetime.utcnow()
        self.db.commit()
        self.db.refresh(draft)

        return RequestSendApprovalResponse(
            draft_id=draft.id,
            approval_request_id=approval_id,
            status=EmailDraftStatus.PENDING_APPROVAL,
            message="Approval required before sending email.",
        )

    def mark_approval_decision(self, draft_id: str, approved: bool) -> Optional[EmailDraftResponse]:
        draft = self.db.query(EmailDraft).filter(EmailDraft.id == draft_id).first()
        if not draft:
            return None

        draft.status = (
            EmailDraftStatus.APPROVED.value if approved else EmailDraftStatus.REJECTED.value
        )
        draft.updated_at = datetime.utcnow()
        self.db.commit()
        self.db.refresh(draft)
        return self._to_response(draft)

    def send_draft(self, draft_id: str, force_mock: Optional[bool] = None) -> SendEmailResult:
        draft = self.db.query(EmailDraft).filter(EmailDraft.id == draft_id).first()
        if not draft:
            return SendEmailResult(
                draft_id=draft_id,
                status=EmailDraftStatus.FAILED,
                provider="none",
                detail="Draft not found.",
            )

        if draft.status == EmailDraftStatus.SENT.value:
            return SendEmailResult(
                draft_id=draft.id,
                status=EmailDraftStatus.SENT,
                provider="mock_or_api",
                provider_message_id=draft.provider_message_id,
                sent_at=draft.sent_at,
                detail="Email already sent.",
            )

        if get_approval_status is not None and draft.approval_request_id:
            ext_status = str(get_approval_status(self.db, draft.approval_request_id) or "").lower()
            if ext_status == "approved":
                draft.status = EmailDraftStatus.APPROVED.value
            elif ext_status == "rejected":
                draft.status = EmailDraftStatus.REJECTED.value

        if draft.status != EmailDraftStatus.APPROVED.value:
            return SendEmailResult(
                draft_id=draft.id,
                status=EmailDraftStatus(draft.status),
                provider="blocked_by_hitl",
                detail=(
                    f"Send blocked: draft status is '{draft.status}'. "
                    "Request approval and confirm before sending."
                ),
            )

        use_mock = (
            force_mock
            if force_mock is not None
            else os.getenv("EMAIL_MOCK_MODE", "true").lower() in {"1", "true", "yes"}
        )

        try:
            if use_mock:
                msg_id = f"mock_msg_{uuid.uuid4().hex[:14]}"
                provider = "mock_email_client"
            else:
                msg_id, provider = self._dispatch_external_email(draft)

            now = datetime.utcnow()
            draft.status = EmailDraftStatus.SENT.value
            draft.provider_message_id = msg_id
            draft.last_error = None
            draft.sent_at = now
            draft.updated_at = now
            self.db.commit()
            self.db.refresh(draft)

            return SendEmailResult(
                draft_id=draft.id,
                status=EmailDraftStatus.SENT,
                provider=provider,
                provider_message_id=msg_id,
                sent_at=now,
                detail="Email sent successfully.",
            )
        except Exception as exc:
            draft.status = EmailDraftStatus.FAILED.value
            draft.last_error = str(exc)
            draft.updated_at = datetime.utcnow()
            self.db.commit()
            return SendEmailResult(
                draft_id=draft.id,
                status=EmailDraftStatus.FAILED,
                provider="mock_email_client" if use_mock else "external_api",
                detail=f"Failed to send email: {exc}",
            )

    def _dispatch_external_email(self, draft: EmailDraft) -> tuple[str, str]:
        raise NotImplementedError(
            "External email API provider is not configured; set EMAIL_MOCK_MODE=true for mock sending."
        )

def execute_email_or_notes_tool(db, tool_name: str, arguments: dict):
    from app.email.schemas import DraftGenerateRequest
    from app.notes.schemas import NoteCreate, NoteSummaryRequest, NoteUpdate
    from app.notes.service import NotesService

    email_svc = EmailService(db)
    notes_svc = NotesService(db)

    if tool_name == "create_draft":
        return email_svc.generate_draft(DraftGenerateRequest.model_validate(arguments))
    if tool_name == "request_send":
        return email_svc.request_send_approval(arguments["draft_id"])
    if tool_name == "list_notes":
        return notes_svc.list_notes(
            tag=arguments.get("tag"),
            query=arguments.get("query") or arguments.get("q"),
        )
    if tool_name == "create_note":
        return notes_svc.create_note(NoteCreate.model_validate(arguments))
    if tool_name == "update_note":
        note_id = arguments["note_id"]
        patch = {k: v for k, v in arguments.items() if k != "note_id"}
        return notes_svc.update_note(note_id, NoteUpdate.model_validate(patch))
    if tool_name == "summarize_note":
        note_id = arguments["note_id"]
        req_data = {k: v for k, v in arguments.items() if k != "note_id"}
        return notes_svc.summarize_note(note_id, NoteSummaryRequest.model_validate(req_data))

    raise ValueError(f"Unsupported tool name for email/notes module: {tool_name}")
