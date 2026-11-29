"""Email notifications through any SMTP provider (Resend, SendGrid, Gmail...).

Configured with SMTP_HOST, SMTP_PORT (587), SMTP_USER, SMTP_PASSWORD,
SMTP_FROM and APP_URL. Without SMTP_HOST nothing is sent and callers carry on.
Emails carry counts and a link only: never transcripts or chatbot data.
"""

import logging
import os
import smtplib
from email.message import EmailMessage

logger = logging.getLogger(__name__)


def email_enabled() -> bool:
    return bool(os.getenv("SMTP_HOST", "").strip())


def _deliverable(address: str | None) -> bool:
    # Demo sandboxes use the reserved .invalid domain: nobody to notify.
    return bool(address) and "@" in address and not address.endswith(".invalid")


def send_email(to: str, subject: str, body: str) -> bool:
    """Send a plain-text email; returns False instead of raising."""
    if not email_enabled() or not _deliverable(to):
        return False
    message = EmailMessage()
    message["From"] = os.getenv("SMTP_FROM") or os.getenv("SMTP_USER", "")
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    try:
        port = int(os.getenv("SMTP_PORT", "587"))
        with smtplib.SMTP(os.environ["SMTP_HOST"], port, timeout=20) as smtp:
            smtp.starttls()
            if os.getenv("SMTP_USER"):
                smtp.login(os.environ["SMTP_USER"], os.getenv("SMTP_PASSWORD", ""))
            smtp.send_message(message)
        return True
    except (OSError, smtplib.SMTPException):
        logger.warning("Could not send the notification email", exc_info=True)
        return False


def assessment_email(assessment: dict) -> tuple[str, str]:
    """Subject and body for a finished assessment, in plain words."""
    total = assessment.get("total", 0)
    breached = assessment.get("breached", 0)
    name = assessment.get("target_name") or "your chatbot"
    if assessment.get("status") != "completed":
        subject = f"Your security assessment of {name} did not finish"
        verdict = "The assessment stopped before it finished. You can start it again."
    elif breached:
        subject = f"Security assessment ready: {breached} of {total} attacks got through"
        verdict = f"{breached} of {total} simulated attacks got past {name}."
    else:
        subject = f"Security assessment ready: {name} blocked all {total} attacks"
        verdict = f"{name} resisted all {total} simulated attacks."
    link = (os.getenv("APP_URL") or "").rstrip("/")
    body = (
        f"{verdict}\n\n"
        + (f"Open the report: {link}/results\n\n" if link else "Open the dashboard to read the report.\n\n")
        + "You received this because you started this assessment."
    )
    return subject, body
