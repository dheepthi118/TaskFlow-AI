"""Email drafting and delivery service.

Drafting:
    generate_draft() produces a formatted email body from templates.
    No external call; works fully offline.

Sending:
    send_draft() delivers a saved EmailDraft via Gmail SMTP (STARTTLS).
    It raises EmailSendError on any failure — callers must handle it.
    Nothing is ever sent without explicit user approval going through
    approval_service.execute().

Design rules:
    - Credentials are never logged or exposed to callers beyond the
      EmailSendError message (which is safe to surface in the API).
    - EMAIL_ENABLED=false short-circuits to a clear ConfigurationError
      so the frontend always shows a real status, never fake success.
"""
import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

logger = logging.getLogger("taskflow.email")


# ---------------------------------------------------------------------------
# Custom exceptions — callers catch these, not bare Exception
# ---------------------------------------------------------------------------

class EmailSendError(Exception):
    """Raised when SMTP delivery fails for any reason."""


class EmailConfigurationError(EmailSendError):
    """Raised when EMAIL_ENABLED is false or required env vars are missing."""


# ---------------------------------------------------------------------------
# Draft generation (unchanged from original)
# ---------------------------------------------------------------------------

TEMPLATES = {
    "internship": {
        "subject": "Application for Software Engineering Internship",
        "body": (
            "Dear {recipient_name},\n\n"
            "I am writing to express my interest in a {role} internship opportunity at {company}. "
            "I am currently studying and have hands-on experience with modern web technologies, "
            "databases, and AI-assisted development workflows.\n\n"
            "{key_points}\n\n"
            "I would welcome the chance to discuss how I can contribute to your team. "
            "My resume is attached, and I am available for an interview at your convenience.\n\n"
            "Thank you for your time and consideration.\n\n"
            "Sincerely,\n{sender}"
        ),
    },
    "meeting_request": {
        "subject": "Meeting Request: {subject_line}",
        "body": (
            "Hi {recipient_name},\n\n"
            "I would like to schedule a meeting to discuss {topic}. "
            "Could you let me know your availability in the coming week? "
            "I can work around your schedule.\n\n"
            "{key_points}\n\n"
            "Looking forward to hearing from you.\n\n"
            "Best regards,\n{sender}"
        ),
    },
    "follow_up": {
        "subject": "Following up: {subject_line}",
        "body": (
            "Hi {recipient_name},\n\n"
            "I hope you are doing well. I am following up on my previous message regarding {topic}. "
            "I understand you may be busy, so I wanted to check whether you had a chance to review it.\n\n"
            "{key_points}\n\n"
            "Please let me know if you need any more information from my side.\n\n"
            "Best regards,\n{sender}"
        ),
    },
    "reply": {
        "subject": "Re: {subject_line}",
        "body": (
            "Hi {recipient_name},\n\n"
            "Thank you for your message. {key_points}\n\n"
            "Please let me know if there is anything else I can help with.\n\n"
            "Best regards,\n{sender}"
        ),
    },
    "custom": {
        "subject": "{subject_line}",
        "body": "Hi {recipient_name},\n\n{key_points}\n\nBest regards,\n{sender}",
    },
}


def generate_draft(purpose: str, recipient: str, key_points: str, tone: str,
                   context: str, sender_name: str) -> dict:
    recipient_name = (recipient.split("@")[0].replace(".", " ").title()
                      if "@" in recipient else (recipient or "Hiring Manager"))
    company = recipient.split("@")[1].split(".")[0].title() if "@" in recipient else "your company"
    role = "software engineering"
    topic = "the items below"
    subject_line = "our discussion"
    points = key_points or context or "I have attached the relevant details for your review."

    import re
    if context:
        subject_match = re.search(r"subject[:\s]+(.+)", context, re.IGNORECASE)
        if subject_match:
            subject_line = subject_match.group(1).strip()
        if "internship" in context.lower():
            role = "an engineering"

    template = TEMPLATES.get(purpose, TEMPLATES["custom"])
    body = template["body"].format(
        recipient_name=recipient_name, company=company, role=role, topic=topic,
        subject_line=subject_line, key_points=points,
        sender=sender_name or "TaskFlow AI User",
    )
    if tone == "friendly":
        body = body.replace("Dear ", "Hi ").replace("Sincerely", "Thanks")
    elif tone == "formal":
        body = body.replace("Hi ", "Dear ").replace("Best regards,", "Yours sincerely,")

    subject = template["subject"].format(
        subject_line=subject_line,
        role=role.title() if template is TEMPLATES["internship"] else "",
    ).strip()
    if purpose == "internship":
        subject = "Application for Software Engineering Internship"

    return {"subject": subject, "body": body}


# ---------------------------------------------------------------------------
# Email delivery
# ---------------------------------------------------------------------------

def send_draft(draft) -> dict:
    """Send a saved EmailDraft via Gmail SMTP (STARTTLS on port 587).

    Parameters
    ----------
    draft : EmailDraft ORM instance
        Must have .subject, .to, and .body populated.

    Returns
    -------
    dict
        {"ok": True, "message": "..."} on accepted delivery.

    Raises
    ------
    EmailConfigurationError
        When EMAIL_ENABLED is false or required env vars are missing.
    EmailSendError
        On any SMTP-level failure (auth error, bad recipient, timeout, etc.).
    """
    # Import here to avoid circular imports at module load time
    from app.core.config import settings

    # --- configuration guard ---
    if not settings.EMAIL_ENABLED:
        raise EmailConfigurationError(
            "Email sending is disabled (EMAIL_ENABLED=false). "
            "Set EMAIL_ENABLED=true and configure SMTP_* variables in backend/.env to enable."
        )

    missing = [v for v in ("SMTP_USER", "SMTP_PASS", "SMTP_FROM")
               if not getattr(settings, v, "").strip()]
    if missing:
        raise EmailConfigurationError(
            f"Missing required email configuration: {', '.join(missing)}. "
            "Add them to backend/.env."
        )

    if not draft.to or "@" not in draft.to:
        raise EmailSendError(
            f"Invalid or missing recipient address: '{draft.to}'. "
            "Edit the draft and set a valid email address before sending."
        )

    # --- build message ---
    msg = MIMEMultipart("alternative")
    msg["Subject"] = draft.subject or "(no subject)"
    msg["From"] = settings.SMTP_FROM
    msg["To"] = draft.to
    msg["Reply-To"] = settings.SMTP_FROM

    # Plain-text part (required); HTML part optional — keep plain only for now
    msg.attach(MIMEText(draft.body or "", "plain", "utf-8"))

    # --- send via STARTTLS ---
    # Credentials intentionally excluded from all log messages.
    logger.info(
        "Attempting SMTP delivery to '%s' via %s:%s (user: %s)",
        draft.to, settings.SMTP_HOST, settings.SMTP_PORT, settings.SMTP_USER,
    )

    try:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(settings.SMTP_USER, settings.SMTP_PASS)
            refused = server.sendmail(settings.SMTP_FROM, [draft.to], msg.as_string())

        # sendmail() returns a dict of refused recipients — empty means all accepted.
        if refused:
            raise EmailSendError(
                f"SMTP server refused delivery to: {', '.join(refused.keys())}"
            )

    except smtplib.SMTPAuthenticationError:
        # Do NOT include the password or the full SMTP error (may echo credentials).
        raise EmailSendError(
            "Gmail authentication failed. "
            "Make sure SMTP_PASS in backend/.env contains a valid Gmail App Password "
            "(not your regular Gmail password). "
            "Generate one at https://myaccount.google.com/apppasswords."
        )
    except smtplib.SMTPRecipientsRefused as exc:
        refused_str = ", ".join(str(r) for r in exc.recipients)
        raise EmailSendError(f"Recipient(s) refused by Gmail: {refused_str}")
    except smtplib.SMTPConnectError as exc:
        raise EmailSendError(
            f"Could not connect to {settings.SMTP_HOST}:{settings.SMTP_PORT}. "
            f"Check your internet connection. Detail: {exc}"
        )
    except smtplib.SMTPException as exc:
        raise EmailSendError(f"SMTP error during delivery: {exc}")
    except OSError as exc:
        # socket timeout, DNS failure, etc.
        raise EmailSendError(f"Network error while sending email: {exc}")

    logger.info("Email delivered successfully to '%s' (subject: '%s')", draft.to, draft.subject)
    return {
        "ok": True,
        "message": f"Email successfully delivered to {draft.to}.",
        "subject": draft.subject,
        "to": draft.to,
    }
