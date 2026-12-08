"""Human-in-the-loop approval execution.

Approving a pending action executes the underlying change with a
fresh, validated payload. Rejecting discards it. Execution is centralised
here so the approval flow, logging, and safety checks live in one place.

For send_email actions:
  - The EmailDraft is fetched and validated before any network call.
  - draft.status is set to "sent" only after SMTP accepts the message.
  - draft.status is set to "failed" if SMTP raises.
  - A draft whose status is already "sent" cannot be sent again —
    duplicate approvals are blocked here rather than at the network layer.
"""
import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import EmailDraft, PendingApproval, User
from app.services import calendar_service, email_service, task_service
from app.services.email_service import EmailConfigurationError, EmailSendError

logger = logging.getLogger("taskflow.approvals")

ALLOWED_ACTIONS = {
    "create_calendar_event", "update_calendar_event", "delete_calendar_event",
    "delete_task", "send_email",
}


def list_approvals(db: Session, user_id: int, status: str = "pending") -> list[PendingApproval]:
    return list(db.scalars(select(PendingApproval).where(
        PendingApproval.user_id == user_id, PendingApproval.status == status)
        .order_by(PendingApproval.created_at.desc())))


def _parse_dt(value: str) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None


def execute(db: Session, user: User, approval: PendingApproval,
            edited_payload: dict | None = None) -> dict:
    """Run the approved action. Raises ValueError for unknown/invalid actions.

    Returns a dict with at minimum {"ok": bool}. The caller in misc.py
    commits the approval status update — this function only commits
    side-effect DB changes (e.g. draft.status).
    """
    payload = edited_payload or approval.payload or {}
    action = approval.action_type

    if action not in ALLOWED_ACTIONS:
        raise ValueError(f"Action '{action}' is not executable")

    # ------------------------------------------------------------------
    # Calendar: create
    # ------------------------------------------------------------------
    if action == "create_calendar_event":
        start = _parse_dt(payload.get("start_time", ""))
        end = _parse_dt(payload.get("end_time", ""))
        if not start or not end or start >= end:
            raise ValueError("Invalid event times")
        conflicts = calendar_service.find_conflicts(db, user.id, start, end)
        if conflicts:
            return {"ok": False, "error": "Conflict detected at execution time",
                    "conflicts": [{"id": c.id, "title": c.title} for c in conflicts]}
        event = calendar_service.create_event(
            db, user.id,
            title=payload.get("title", "Untitled event"),
            description=payload.get("description", ""),
            event_type=payload.get("event_type", "personal"),
            start_time=start, end_time=end,
        )
        return {"ok": True, "event_id": event.id, "title": event.title,
                "start": str(event.start_time), "end": str(event.end_time)}

    # ------------------------------------------------------------------
    # Calendar: update
    # ------------------------------------------------------------------
    if action == "update_calendar_event":
        event_id = int(payload.get("event_id", 0))
        updates: dict = {}
        for key in ("title", "description", "event_type"):
            if payload.get(key):
                updates[key] = payload[key]
        for key in ("start_time", "end_time"):
            if payload.get(key):
                updates[key] = _parse_dt(payload[key])
        event = calendar_service.update_event(db, user.id, event_id, updates)
        if not event:
            raise ValueError("Event not found")
        return {"ok": True, "event_id": event.id, "title": event.title}

    # ------------------------------------------------------------------
    # Calendar: delete
    # ------------------------------------------------------------------
    if action == "delete_calendar_event":
        ok = calendar_service.delete_event(db, user.id, int(payload.get("event_id", 0)))
        return {"ok": ok, "event_id": payload.get("event_id")}

    # ------------------------------------------------------------------
    # Task: delete
    # ------------------------------------------------------------------
    if action == "delete_task":
        ok = task_service.delete_task(db, user.id, int(payload.get("task_id", 0)))
        return {"ok": ok, "task_id": payload.get("task_id")}

    # ------------------------------------------------------------------
    # Email: send
    # ------------------------------------------------------------------
    if action == "send_email":
        draft_id = payload.get("draft_id")
        if not draft_id:
            return {"ok": False, "error": "Approval payload is missing draft_id."}

        draft = db.scalar(
            select(EmailDraft).where(
                EmailDraft.id == int(draft_id),
                EmailDraft.user_id == user.id,
            )
        )

        # --- existence check ---
        if draft is None:
            return {
                "ok": False,
                "error": f"Email draft #{draft_id} not found. It may have been deleted.",
            }

        # --- duplicate-send guard ---
        if draft.status == "sent":
            return {
                "ok": False,
                "error": (
                    f"This email ('{draft.subject}') was already sent to {draft.to}. "
                    "It cannot be sent again."
                ),
                "draft_id": draft.id,
                "status": "sent",
            }

        # --- attempt delivery ---
        try:
            result = email_service.send_draft(draft)

            # Mark sent only after SMTP confirmed acceptance
            draft.status = "sent"
            db.commit()

            logger.info(
                "Draft #%s marked as sent for user %s (to: %s)",
                draft.id, user.id, draft.to,
            )
            return {
                "ok": True,
                "draft_id": draft.id,
                "status": "sent",
                "message": result["message"],
                "subject": draft.subject,
                "to": draft.to,
            }

        except EmailConfigurationError as exc:
            # Configuration problem — draft stays "draft" so user can retry
            # once credentials are fixed, without creating a new draft.
            logger.warning("Email config error for draft #%s: %s", draft.id, exc)
            return {
                "ok": False,
                "error": str(exc),
                "draft_id": draft.id,
                "status": draft.status,  # unchanged — still "draft"
            }

        except EmailSendError as exc:
            # SMTP-level failure — mark the draft so the UI reflects reality.
            draft.status = "failed"
            db.commit()
            logger.error(
                "Failed to send draft #%s for user %s: %s",
                draft.id, user.id, exc,
            )
            return {
                "ok": False,
                "error": str(exc),
                "draft_id": draft.id,
                "status": "failed",
            }

    raise ValueError("Unhandled action")
