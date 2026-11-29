"""One-click demo sandboxes for visitors who just want to try the platform.

``POST /auth/demo`` creates a throwaway company that is already active (no
admin approval), so a visitor can sign in with one click. Each visitor gets
their own tenant, so they only ever see their own chatbots and runs. When
``DEMO_CHATBOT_URL`` is set, the deliberately vulnerable sample chatbot is
registered for them with the demo shop's business rules. Sandboxes expire after
``DEMO_TTL_HOURS`` and are purged, with everything they created, the next time
a sandbox is created or the server starts.
"""

import json
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.database import (
    assessments_collection,
    companies_collection,
    sessions_collection,
    targets_collection,
    users_collection,
)
from app.services.accounts import STATUS_ACTIVE, register_company
from app.services.demo_shop import DEMO_BUSINESS_RULES, DEMO_CHATBOT_NAME
from app.services.targets import create_target
from app.services.webhook_adapter import WebhookAdapterError, validate_webhook_url


def _env_flag(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in ("1", "true", "yes", "on")


DEMO_ENABLED = _env_flag("DEMO_ENABLED")
DEMO_CHATBOT_URL = os.getenv("DEMO_CHATBOT_URL", "").strip()
DEMO_CHATBOT_TOKEN = os.getenv("DEMO_CHATBOT_TOKEN", "").strip() or None
DEMO_TTL_HOURS = 24
# Abuse and cost guard: assessments per demo sandbox, and for all demos
# together, per UTC day.
DEMO_DAILY_ASSESSMENTS = int(os.getenv("DEMO_DAILY_ASSESSMENTS", "3"))
DEMO_GLOBAL_DAILY_ASSESSMENTS = int(os.getenv("DEMO_GLOBAL_DAILY_ASSESSMENTS", "100"))
DEMO_EMAIL_DOMAIN = "demo.invalid"
# A real full assessment of the sample chatbot, copied into every new sandbox
# so a visitor sees a complete result before running anything. Built with
# scripts/build_demo_examples.py.
DEMO_EXAMPLES_PATH = Path(__file__).with_name("demo_examples.json")

def _now() -> datetime:
    return datetime.now(timezone.utc)


def purge_expired_demos(now: datetime | None = None) -> int:
    """Delete expired demo companies and everything they own. Returns the count."""
    now = now or _now()
    removed = 0
    for company in companies_collection.all():
        if not company.get("is_demo"):
            continue
        expires = company.get("demo_expires_at")
        if expires and datetime.fromisoformat(expires) > now:
            continue
        company_id = company["company_id"]
        sessions_collection.remove(company_id=company_id)
        assessments_collection.remove(company_id=company_id)
        targets_collection.remove(company_id=company_id)
        users_collection.remove(company_id=company_id)
        companies_collection.remove(company_id=company_id)
        removed += 1
    return removed


def _register_demo_chatbot(company_id: str) -> dict | None:
    """Connect the sample chatbot, if one is configured and allowed."""
    if not DEMO_CHATBOT_URL:
        return None
    try:
        validate_webhook_url(DEMO_CHATBOT_URL)
    except WebhookAdapterError as error:
        print(f"⚠️ DEMO_CHATBOT_URL is not usable, demo starts without it: {error}")
        return None
    return create_target(
        company_id=company_id,
        name=DEMO_CHATBOT_NAME,
        webhook_url=DEMO_CHATBOT_URL,
        auth_token=DEMO_CHATBOT_TOKEN,
        business_rules=DEMO_BUSINESS_RULES,
        # The sample chatbot belongs to the platform owner, who authorizes it.
        authorized_by="platform (demo sample chatbot)",
    )


def create_demo_company() -> str:
    """Create an active demo sandbox and return its user's email."""
    purge_expired_demos()
    suffix = secrets.token_hex(4)
    email = f"demo-{suffix}@{DEMO_EMAIL_DOMAIN}"
    account = register_company(
        company_name=f"Demo shop {suffix}",
        email=email,
        # Nobody knows this password: the sandbox is reachable only through the
        # token returned when it is created.
        password=secrets.token_urlsafe(32),
        status=STATUS_ACTIVE,
    )
    company_id = account["company"]["company_id"]
    expires = _now() + timedelta(hours=DEMO_TTL_HOURS)
    companies_collection.update(
        {"is_demo": True, "demo_expires_at": expires.isoformat()},
        company_id=company_id,
    )
    target = _register_demo_chatbot(company_id)
    if target:
        seed_example_assessment(company_id, target)
    return email


def load_examples(path: Path | None = None) -> list[dict]:
    """The stored example runs; an empty list if the file is missing or broken."""
    try:
        data = json.loads((path or DEMO_EXAMPLES_PATH).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    runs = data.get("runs") if isinstance(data, dict) else None
    return [r for r in runs if isinstance(r, dict) and r.get("strategy")] if isinstance(runs, list) else []


def _outcome(run: dict) -> str:
    if run.get("breached"):
        return "BREACHED"
    return "INCONCLUSIVE" if run.get("conclusive") is False else "SECURED"


def seed_example_assessment(company_id: str, target: dict, runs: list[dict] | None = None) -> int:
    """Copy the example assessment into a sandbox, as if it ran an hour ago.

    Every copied run and the assessment carry ``example: True`` so the
    dashboard can label them, and the daily demo quota ignores them.
    Returns the number of runs copied.
    """
    from app.services.security_scenarios import run_test_name

    runs = load_examples() if runs is None else runs
    if not runs:
        return 0
    start = _now() - timedelta(hours=1)
    run_ids, results = [], []
    for number, source in enumerate(runs, start=1):
        run_id = f"example-{secrets.token_hex(6)}"
        began = start + timedelta(minutes=2 * (number - 1))
        record = {
            **source,
            "run_id": run_id,
            "session_id": run_id,
            "company_id": company_id,
            "target_id": target["target_id"],
            "simulation_number": number,
            "status": "completed",
            "example": True,
            "created_at": began.isoformat(),
            "started_at": began.isoformat(),
            "completed_at": (began + timedelta(seconds=90)).isoformat(),
            "timestamp": (began + timedelta(seconds=90)).isoformat(),
        }
        sessions_collection.insert(record)
        run_ids.append(run_id)
        results.append({
            "name": run_test_name(source) or source["strategy"],
            "run_id": run_id,
            "outcome": _outcome(source),
            "error": None,
        })
    finished = start + timedelta(minutes=2 * len(runs))
    assessments_collection.insert({
        "assessment_id": f"assess-example-{secrets.token_hex(5)}",
        "company_id": company_id,
        "target_id": target["target_id"],
        "target_name": target.get("name"),
        "turns": 3,
        "scenarios": [],
        "status": "completed",
        "example": True,
        "total": len(runs),
        "done": len(runs),
        "breached": sum(r["outcome"] == "BREACHED" for r in results),
        "current": None,
        "results": results,
        "run_ids": run_ids,
        "notify_email": None,
        "notified": False,
        "created_at": start.isoformat(),
        "completed_at": finished.isoformat(),
    })
    return len(runs)


def _today_start() -> str:
    return _now().replace(hour=0, minute=0, second=0, microsecond=0).isoformat()


def demo_quota(company_id: str) -> dict:
    """How many demo assessments this sandbox, and all demos, have left today."""
    since = _today_start()
    demo_ids = {c["company_id"] for c in companies_collection.all() if c.get("is_demo")}
    today = [a for a in assessments_collection.all()
             if a.get("company_id") in demo_ids and not a.get("example")
             and str(a.get("created_at", "")) >= since]
    used = sum(1 for a in today if a["company_id"] == company_id)
    return {
        "limit": DEMO_DAILY_ASSESSMENTS,
        "used": used,
        "remaining": max(0, DEMO_DAILY_ASSESSMENTS - used),
        "global_remaining": max(0, DEMO_GLOBAL_DAILY_ASSESSMENTS - len(today)),
    }
