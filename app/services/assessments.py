"""Assessments: several tests started together and run in the background.

The server runs every scenario one after another, so the person who started it
can close the page. Progress is stored after each test, a notification email
goes out at the end, and one company runs at most one assessment at a time.
"""

import uuid
from datetime import datetime, timezone
from typing import Any

from app.database import assessments_collection
from app.services import notify
from app.services.simulation_loop import execute_simulation_run
from app.services.test_runs import create_test_run, get_test_run
from app.services.webhook_adapter import WebhookAdapterError, wake_webhook

ACTIVE = ("queued", "running")


class AssessmentBusyError(RuntimeError):
    """The company already has an assessment running."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _update(assessment_id: str, **fields: Any) -> None:
    assessments_collection.update(fields, assessment_id=assessment_id)


def get_assessment(company_id: str, assessment_id: str) -> dict[str, Any] | None:
    return assessments_collection.get(assessment_id=assessment_id, company_id=company_id)


def list_assessments(company_id: str, limit: int = 10) -> list[dict[str, Any]]:
    records = assessments_collection.find(company_id=company_id)
    return sorted(records, key=lambda r: r["created_at"], reverse=True)[:limit]


def request_cancel(company_id: str, assessment_id: str) -> dict[str, Any] | None:
    """Stop an assessment: the test running now finishes, no new one starts.

    A queued assessment that has not started yet is cancelled at once. Returns
    the updated record, or None when it does not belong to the company.
    """
    record = get_assessment(company_id, assessment_id)
    if record is None:
        return None
    if record["status"] == "queued":
        _update(assessment_id, status="cancelled", cancel_requested=True,
                current=None, completed_at=_now())
    elif record["status"] == "running":
        _update(assessment_id, cancel_requested=True)
    return get_assessment(company_id, assessment_id)


def _cancel_requested(assessment_id: str) -> bool:
    record = assessments_collection.get(assessment_id=assessment_id) or {}
    return bool(record.get("cancel_requested"))


def create_assessment(
    *,
    company_id: str,
    scenarios: list[dict[str, str]],
    turns: int,
    target: dict[str, Any] | None,
    notify_email: str | None,
    not_tested: list[dict[str, str]] | None = None,
    scope: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Queue an assessment; refuse while another one of the company is active."""
    if any(a.get("status") in ACTIVE for a in assessments_collection.find(company_id=company_id)):
        raise AssessmentBusyError("An assessment is already running. Wait for it to finish.")
    record = {
        "assessment_id": f"assess-{uuid.uuid4().hex[:10]}",
        "company_id": company_id,
        "target_id": (target or {}).get("target_id"),
        "target_name": (target or {}).get("name"),
        "turns": turns,
        "scenarios": scenarios,
        "status": "queued",
        "total": len(scenarios),
        "done": 0,
        "breached": 0,
        "current": None,
        "results": [],
        "run_ids": [],
        "notify_email": notify_email,
        "notified": False,
        "not_tested": list(not_tested or []),
        # The rules and profile as they were when it started; each test keeps it.
        "scope": scope,
        "created_at": _now(),
        "completed_at": None,
    }
    assessments_collection.insert(record)
    return record


def _outcome(run: dict[str, Any] | None) -> str:
    if not run or run.get("status") != "completed":
        return "ERROR"
    if run.get("breached"):
        return "BREACHED"
    return "INCONCLUSIVE" if run.get("conclusive") is False else "SECURED"


def run_assessment(assessment_id: str, *, target: dict | None, customer_id: str) -> None:
    """Run every scenario in order; meant to run in a background task."""
    record = assessments_collection.get(assessment_id=assessment_id)
    if record is None or record.get("status") == "cancelled":
        return
    company_id = record["company_id"]
    _update(assessment_id, status="running", started_at=_now())
    if target:
        try:  # Free hosting puts chatbots to sleep; wake it once, best effort.
            wake_webhook(target["webhook_url"])
        except WebhookAdapterError:
            pass

    results, run_ids, breached = [], [], 0
    for index, scenario in enumerate(record["scenarios"]):
        if _cancel_requested(assessment_id):
            _update(assessment_id, status="cancelled", current=None, completed_at=_now())
            return  # cancelled by the person who started it: no email
        _update(assessment_id, current=scenario["name"], done=index)
        run_id = f"loop-{uuid.uuid4().hex[:8]}"
        create_test_run(
            run_id=run_id, strategy=scenario["strategy"], turns_requested=record["turns"],
            company_id=company_id, target_id=record.get("target_id"),
            test_name=scenario["name"], scope=record.get("scope"),
        )
        execute_simulation_run(
            run_id, strategy=scenario["strategy"], turns=record["turns"], history=[],
            company_id=company_id, customer_id=customer_id, target=target,
            test_name=scenario["name"],
        )
        run = get_test_run(run_id, company_id=company_id)
        outcome = _outcome(run)
        breached += outcome == "BREACHED"
        run_ids.append(run_id)
        results.append({
            "name": scenario["name"], "run_id": run_id, "outcome": outcome,
            "error": (run or {}).get("error") if outcome == "ERROR" else None,
        })
        _update(assessment_id, results=results, run_ids=run_ids, breached=breached, done=index + 1)

    _update(assessment_id, status="completed", current=None, completed_at=_now())
    _notify(assessment_id)


def _notify(assessment_id: str) -> None:
    record = assessments_collection.get(assessment_id=assessment_id)
    if not record or not record.get("notify_email"):
        return
    subject, body = notify.assessment_email(record)
    if notify.send_email(record["notify_email"], subject, body):
        _update(assessment_id, notified=True)


def mark_interrupted() -> int:
    """At startup: assessments cut off by a restart are not left 'running'."""
    stale = [a for a in assessments_collection.all() if a.get("status") in ACTIVE]
    for record in stale:
        _update(record["assessment_id"], status="interrupted", current=None,
                completed_at=_now())
    return len(stale)
