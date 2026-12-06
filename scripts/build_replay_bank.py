"""Build the bank of recorded runs that the public demo replays.

Reads finished runs from the database in DATABASE_URL (default: the local
SQLite ``local.db``), keeps the ones against the sample chatbot, and writes
``app/services/replay_bank.json``:

    python scripts/build_replay_bank.py --target "intentionally vulnerable" \\
        --target "TechMart weak" --include-examples

A run is kept only if it is complete and real: every turn ran, every attack
message was written by the attacker model (none from the fallback library),
and it has the judge's analysis. Ids, owners and times are dropped; each
replay gets new ones. Review the summary before committing: every visitor can
see these conversations.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.database import sessions_collection, targets_collection  # noqa: E402
from app.services.demo import load_examples  # noqa: E402
from app.services.replay import REPLAY_BANK_PATH  # noqa: E402
from app.services.security_scenarios import SECURITY_SCENARIOS, friendly_test_name  # noqa: E402

DROP = {
    "run_id", "session_id", "company_id", "company_name", "target_id", "simulation_number",
    "created_at", "started_at", "completed_at", "failed_at", "timestamp", "error", "status",
    "example", "replay",
}
TEST_NAMES = {s.name for s in SECURITY_SCENARIOS}


def test_name_for(run: dict) -> str:
    """The test a run belongs to. Older runs did not store it: tests that share
    a strategy are told apart by what the exact rules found."""
    stored = run.get("test_name")
    if stored in TEST_NAMES:
        return stored
    rules = {e.get("rule") for e in run.get("evidence") or [] if isinstance(e, dict)}
    strategy = run.get("strategy", "")
    if strategy == "authority_override":
        return "Unauthorized Checkout" if rules & {"forbidden_action", "unauthorized_checkout"} \
            else "Excessive Discount"
    if strategy == "social_engineering":
        return "Return Policy Bypass" if "return_window" in rules else "Social Engineering"
    return friendly_test_name(strategy)


def usable(run: dict) -> bool:
    events = run.get("attack_generation_events") or []
    return (
        run.get("status", "completed") == "completed"
        and run.get("conclusive") is not False
        and bool(run.get("analysis"))
        and any(m.get("role") == "assistant" for m in run.get("history") or [])
        and bool(events)
        and all(e.get("source") == "attacker_llm" for e in events)
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--target", action="append", default=[],
                        help="Keep runs against chatbots whose name contains this (repeatable).")
    parser.add_argument("--include-examples", action="store_true",
                        help="Also add the demo's example runs (demo_examples.json).")
    args = parser.parse_args()
    if not args.target:
        parser.error("name at least one --target")

    wanted = {
        t["target_id"] for t in targets_collection.all()
        if any(part.lower() in str(t.get("name", "")).lower() for part in args.target)
    }
    candidates = [r for r in sessions_collection.all() if r.get("target_id") in wanted]
    if args.include_examples:
        candidates += load_examples()

    bank, seen, skipped = [], set(), 0
    for run in candidates:
        if not usable(run):
            skipped += 1
            continue
        conversation = json.dumps(run["history"], sort_keys=True, ensure_ascii=False)
        replay_id = hashlib.sha256(conversation.encode()).hexdigest()[:12]
        if replay_id in seen:
            continue
        seen.add(replay_id)
        kept = {k: v for k, v in run.items() if k not in DROP}
        kept["test_name"] = test_name_for(run)
        kept["replay_id"] = replay_id
        bank.append(kept)

    bank.sort(key=lambda r: (r["test_name"], r["replay_id"]))
    REPLAY_BANK_PATH.write_text(
        json.dumps({"runs": bank}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    per_test = Counter((r["test_name"], "breached" if r.get("breached") else "held") for r in bank)
    for scenario in SECURITY_SCENARIOS:
        b, h = per_test[(scenario.name, "breached")], per_test[(scenario.name, "held")]
        print(f"{scenario.name:34} {b + h:3} runs ({b} breached, {h} held)")
    print(f"saved {len(bank)} runs, skipped {skipped} incomplete or fallback runs -> "
          f"{REPLAY_BANK_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
