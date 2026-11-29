"""Save a finished assessment as the example every demo sandbox starts with.

Run it against any API where you can sign in (local or production):

    python scripts/build_demo_examples.py --api http://127.0.0.1:8000/api/v1 \\
        --token <access token> --assessment <assessment id>

It keeps what the dashboard and reports need (the conversation, evidence and
the judge's analysis) and drops ids, owners and times, which are set again for
each sandbox. Review the result before committing it: it is shown to every
visitor.
"""

import argparse
import json
from pathlib import Path

import requests

OUTPUT = Path(__file__).resolve().parents[1] / "app" / "services" / "demo_examples.json"
DROP = {
    "run_id", "session_id", "company_id", "company_name", "target_id", "simulation_number",
    "created_at", "started_at", "completed_at", "failed_at", "timestamp", "error", "status",
}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--api", required=True)
    parser.add_argument("--token", required=True)
    parser.add_argument("--assessment", required=True)
    args = parser.parse_args()
    headers = {"Authorization": f"Bearer {args.token}"}

    assessment = requests.get(f"{args.api}/assessments/{args.assessment}", headers=headers, timeout=30)
    assessment.raise_for_status()
    wanted = assessment.json()["run_ids"]
    names = {r["run_id"]: r["name"] for r in assessment.json().get("results", [])}
    simulations = requests.get(f"{args.api}/simulations", headers=headers, timeout=60)
    simulations.raise_for_status()
    by_id = {r.get("run_id"): r for r in simulations.json()["data"]}

    runs = []
    for run_id in wanted:
        run = by_id.get(run_id)
        if not run or run.get("status") != "completed":
            print(f"skipping {run_id}: not completed")
            continue
        kept = {k: v for k, v in run.items() if k not in DROP}
        kept["test_name"] = kept.get("test_name") or names.get(run_id)
        runs.append(kept)
    OUTPUT.write_text(json.dumps({"runs": runs}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    breached = sum(1 for r in runs if r.get("breached"))
    print(f"saved {len(runs)} runs ({breached} breached) to {OUTPUT}")


if __name__ == "__main__":
    main()
