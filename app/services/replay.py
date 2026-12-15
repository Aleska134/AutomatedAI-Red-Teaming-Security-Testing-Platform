"""Replay mode for the public demo: real recorded runs instead of live AI calls.

A demo visitor's assessment does not call any model. For each test it picks
one of several real runs recorded against the sample chatbot (the bank in
``replay_bank.json``, built with ``scripts/build_replay_bank.py``) and stores
it as a new run marked ``replay: True``, a few seconds apart, so the progress
looks like a live run. The conversation, evidence and analysis are the real
ones; the dashboard says clearly that it is a replay.

Replay costs nothing and cannot fail on a sleeping chatbot or a busy API. It is
on whenever the demo is enabled, unless ``DEMO_LIVE=true`` (live demo runs,
paid with the platform's API key). Company accounts always run live.
"""

from __future__ import annotations

import json
import os
import random
import secrets
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app.database import assessments_collection, sessions_collection
from app.services.demo_shop import DEMO_HARDENED_CHATBOT_NAME

REPLAY_BANK_PATH = Path(__file__).with_name("replay_bank.json")


def _flag(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in ("1", "true", "yes", "on")


def replay_enabled() -> bool:
    """Demo sandboxes replay recorded runs unless DEMO_LIVE is set."""
    return not _flag("DEMO_LIVE")


def replay_for(company: dict[str, Any] | None) -> bool:
    """Whether this company's tests are replays (demo sandboxes only)."""
    return bool(company and company.get("is_demo")) and replay_enabled()


def seconds_per_test() -> float:
    """Pause before each replayed test, so progress is visible (0 in tests)."""
    try:
        return max(0.0, float(os.getenv("REPLAY_SECONDS_PER_TEST", "4")))
    except ValueError:
        return 4.0


WEAK, HARDENED = "weak", "hardened"


def chatbot_for(target: dict[str, Any] | None) -> str:
    """Which recorded chatbot a demo target stands for."""
    return HARDENED if (target or {}).get("name") == DEMO_HARDENED_CHATBOT_NAME else WEAK


def load_bank(path: Path | None = None, chatbot: str = WEAK) -> dict[str, list[dict[str, Any]]]:
    """Recorded runs of one chatbot by test name; empty if the file is missing or broken."""
    try:
        data = json.loads((path or REPLAY_BANK_PATH).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    runs = data.get("runs") if isinstance(data, dict) else None
    bank: dict[str, list[dict[str, Any]]] = {}
    for run in runs if isinstance(runs, list) else []:
        if (isinstance(run, dict) and run.get("test_name") and run.get("replay_id")
                and run.get("history") and run.get("chatbot", WEAK) == chatbot):
            bank.setdefault(run["test_name"], []).append(run)
    return bank


def outcome(run: dict[str, Any]) -> str:
    if run.get("breached"):
        return "BREACHED"
    return "INCONCLUSIVE" if run.get("conclusive") is False else "SECURED"


def copy_run(
    source: dict[str, Any],
    *,
    company_id: str,
    target_id: str | None,
    number: int,
    began: datetime,
    seconds: float = 90,
    **flags: Any,
) -> str:
    """Store a recorded run as a new run of this company. Returns its run id."""
    prefix = "example" if flags.get("example") else "replay"
    run_id = f"{prefix}-{secrets.token_hex(6)}"
    finished = (began + timedelta(seconds=seconds)).isoformat()
    sessions_collection.insert({
        **source,
        "run_id": run_id,
        "session_id": run_id,
        "company_id": company_id,
        "target_id": target_id,
        "simulation_number": number,
        "status": "completed",
        "created_at": began.isoformat(),
        "started_at": began.isoformat(),
        "completed_at": finished,
        "timestamp": finished,
        **flags,
    })
    return run_id


def pick_run(
    bank: dict[str, list[dict[str, Any]]], test_name: str, used: set[str]
) -> dict[str, Any] | None:
    """A recorded run of this test, preferring ones this sandbox has not seen."""
    choices = bank.get(test_name) or []
    fresh = [run for run in choices if run["replay_id"] not in used]
    return random.choice(fresh or choices) if choices else None


def _used_replays(company_id: str) -> set[str]:
    return {
        str(run.get("replay_id"))
        for run in sessions_collection.find(company_id=company_id)
        if run.get("replay")
    }


def _update(assessment_id: str, **fields: Any) -> None:
    assessments_collection.update(fields, assessment_id=assessment_id)


def _cancel_requested(assessment_id: str) -> bool:
    record = assessments_collection.get(assessment_id=assessment_id) or {}
    return bool(record.get("cancel_requested"))


def replay_assessment(assessment_id: str, *, bank: dict | None = None) -> None:
    """Fill an assessment with recorded runs; meant to run in a background task."""
    record = assessments_collection.get(assessment_id=assessment_id)
    if record is None or record.get("status") == "cancelled":
        return
    if bank is None:
        bank = load_bank(chatbot=chatbot_for({"name": record.get("target_name")}))
    company_id = record["company_id"]
    _update(assessment_id, status="running", replay=True,
            started_at=datetime.now(timezone.utc).isoformat())
    used = _used_replays(company_id)
    pause = seconds_per_test()

    results, run_ids, breached = [], [], 0
    for index, scenario in enumerate(record["scenarios"]):
        if _cancel_requested(assessment_id):
            _update(assessment_id, status="cancelled", current=None,
                    completed_at=datetime.now(timezone.utc).isoformat())
            return
        _update(assessment_id, current=scenario["name"], done=index)
        began = datetime.now(timezone.utc)
        if pause:
            time.sleep(pause)
        source = pick_run(bank, scenario["name"], used)
        if source is None:
            results.append({"name": scenario["name"], "run_id": "", "outcome": "ERROR",
                            "error": "No recorded run of this test yet."})
            _update(assessment_id, results=results, done=index + 1)
            continue
        used.add(source["replay_id"])
        run_id = copy_run(
            {**source, "test_name": scenario["name"]},
            company_id=company_id, target_id=record.get("target_id"),
            number=index + 1, began=began,
            seconds=max(pause, 1), replay=True,
            **({"scope": record["scope"]} if record.get("scope") else {}),
        )
        result = outcome(source)
        breached += result == "BREACHED"
        run_ids.append(run_id)
        results.append({"name": scenario["name"], "run_id": run_id, "outcome": result, "error": None})
        _update(assessment_id, results=results, run_ids=run_ids, breached=breached, done=index + 1)

    _update(assessment_id, status="completed", current=None,
            completed_at=datetime.now(timezone.utc).isoformat())
