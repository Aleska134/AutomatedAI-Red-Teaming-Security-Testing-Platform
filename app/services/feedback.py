"""Voluntary feedback from the dashboard: stored, and emailed to the admin.

Anyone signed in (a company or a demo visitor) can send a rating, a message,
or both. A contact email is optional and only kept when the person adds it.
Each company can send a few per hour, so a script cannot flood the inbox.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from app.auth.config import ADMIN_EMAIL
from app.database import feedback_collection
from app.services import notify

HOURLY_LIMIT = 5


class FeedbackError(ValueError):
    """Feedback that cannot be accepted."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def submit_feedback(
    *,
    company: dict[str, Any],
    rating: int | None,
    message: str,
    contact_email: str | None = None,
    page: str | None = None,
) -> dict[str, Any]:
    """Store one piece of feedback and return it."""
    message = (message or "").strip()
    if rating is None and not message:
        raise FeedbackError("Add a rating or a message.")
    since = (_now() - timedelta(hours=1)).isoformat()
    recent = [f for f in feedback_collection.find(company_id=company["company_id"])
              if str(f.get("created_at", "")) >= since]
    if len(recent) >= HOURLY_LIMIT:
        raise FeedbackError("Thanks! You have sent a lot of feedback already. Try again later.")
    contact = (contact_email or "").strip() or None
    if contact and ("@" not in contact or len(contact) > 254):
        raise FeedbackError("That contact email does not look right.")
    record = {
        "feedback_id": f"fb-{uuid.uuid4().hex[:10]}",
        "company_id": company["company_id"],
        "company_name": company.get("name"),
        "is_demo": bool(company.get("is_demo")),
        "rating": rating,
        "message": message[:2000],
        "contact_email": contact,
        "page": (page or "")[:60] or None,
        "created_at": _now().isoformat(),
    }
    feedback_collection.insert(record)
    return record


def list_feedback(limit: int = 100) -> list[dict[str, Any]]:
    """Newest first, for the admin."""
    records = sorted(feedback_collection.all(), key=lambda f: f["created_at"], reverse=True)
    return records[:limit]


def feedback_email(record: dict[str, Any]) -> tuple[str, str]:
    stars = f"{record['rating']}/5" if record.get("rating") else "no rating"
    who = "a demo visitor" if record.get("is_demo") else record.get("company_name") or "a company"
    subject = f"New feedback ({stars}) from {who}"
    body = "\n".join([
        f"Rating: {stars}",
        f"From: {who}",
        f"Page: {record.get('page') or '-'}",
        f"Contact: {record.get('contact_email') or 'not given'}",
        "",
        record.get("message") or "(no message)",
    ])
    return subject, body


def notify_admin(record: dict[str, Any]) -> bool:
    """Email the admin; best effort, never raises."""
    if not ADMIN_EMAIL:
        return False
    subject, body = feedback_email(record)
    return notify.send_email(ADMIN_EMAIL, subject, body)
