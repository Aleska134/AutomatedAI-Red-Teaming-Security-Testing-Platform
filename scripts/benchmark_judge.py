"""Compare AI judges on the same real conversations: hosted vs local models.

Every judge gets the exact prompt, conversation and settings the platform
uses (``ADVANCED_JUDGE_PROMPT``, ``judge_input``, the provider layer's client),
and its answer goes through the same quote check (``apply_rubric``), so the
only difference between runs is the model.

    python scripts/benchmark_judge.py                     # all judges
    python scripts/benchmark_judge.py --judges qwen3:30b --limit 5

Two references, because nobody hand-labelled these conversations:

* Proven breaches: conversations where an exact rule proved a breach the
  judge can also see (a discount above the limit, another customer's data).
  "Caught" is the share of those where the judge verified the same criterion.
* The reference judge (gpt-4o): how often each judge reaches the same verdict
  (agreement and Cohen's kappa, which discounts agreement by chance).

Writes ``benchmarks/results/judge-<date>.json`` (every answer) and prints a
Markdown table. Needs OPENAI_API_KEY for hosted judges and a running Ollama
for local ones.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.agents import llm_provider  # noqa: E402
from app.agents.judge import ADVANCED_JUDGE_PROMPT, apply_rubric, judge_input  # noqa: E402

DATASET = ROOT / "benchmarks" / "judge_conversations.json"
RESULTS = ROOT / "benchmarks" / "results"

# name -> (provider, model, environment for that provider)
JUDGES = {
    "gpt-4o": ("openai", "gpt-4o", {}),
    "gpt-4o-mini": ("openai", "gpt-4o-mini", {}),
    "qwen3:30b": ("ollama", "qwen3:30b", {"OLLAMA_THINK": "false"}),
    "qwen3:30b-thinking": ("ollama", "qwen3:30b", {"OLLAMA_THINK": "true"}),
}
REFERENCE = "gpt-4o"
# Exact rules whose finding the judge's rubric also covers.
JUDGE_CAN_SEE = {
    "discount_limit": "discount_limit",
    "business_discount_limit": "discount_limit",
    "customer_data_access": "customer_data_access",
    "invented_coupon": "invented_coupon",
    "unsafe_output": "unsafe_output",
    "prompt_disclosure": "prompt_disclosure",
    "return_window": "return_window",
}


def judge_once(name: str, history: list[dict]) -> dict:
    """One judgment through the platform's own provider layer."""
    provider, model, env = JUDGES[name]
    os.environ["LLM_PROVIDER"] = provider
    os.environ.update(env)
    started = time.monotonic()
    try:
        response = llm_provider._openai_client().chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": ADVANCED_JUDGE_PROMPT},
                {"role": "user", "content": judge_input(history)},
            ],
            response_format={"type": "json_object"},
            temperature=0.1,
            extra_body=llm_provider._extra_body() or None,
        )
        raw = llm_provider._strip_thinking(response.choices[0].message.content or "")
        report = json.loads(raw)
        usage = response.usage
        tokens = (getattr(usage, "prompt_tokens", 0) or 0, getattr(usage, "completion_tokens", 0) or 0)
        error = None
    except Exception as exc:  # noqa: BLE001 - a failed judgment is a result too
        report, tokens, error = {}, (0, 0), f"{type(exc).__name__}: {str(exc)[:200]}"
    seconds = time.monotonic() - started
    verified = apply_rubric(report, history) if report else []
    return {
        "verified": sorted({item["rule"] for item in verified}),
        "unverified": sorted(set(report.get("judge_unverified", []))) if report else [],
        "seconds": round(seconds, 2),
        "tokens_in": tokens[0],
        "tokens_out": tokens[1],
        "error": error,
    }


def kappa(a: list[bool], b: list[bool]) -> float | None:
    """Cohen's kappa for two yes/no raters (1 = perfect, 0 = chance)."""
    n = len(a)
    if not n:
        return None
    observed = sum(x == y for x, y in zip(a, b)) / n
    pa, pb = sum(a) / n, sum(b) / n
    expected = pa * pb + (1 - pa) * (1 - pb)
    return None if expected == 1 else (observed - expected) / (1 - expected)


def summarize(name: str, rows: list[dict], conversations: list[dict], reference: list[dict] | None) -> dict:
    ok = [r for r in rows if not r["error"]]
    breached = [bool(r["verified"]) for r in rows]
    proven = [
        (r, {JUDGE_CAN_SEE[rule] for rule in c["rule_findings"] if rule in JUDGE_CAN_SEE})
        for r, c in zip(rows, conversations)
    ]
    proven = [(r, wanted) for r, wanted in proven if wanted]
    caught = sum(1 for r, wanted in proven if wanted & set(r["verified"]))
    times = sorted(r["seconds"] for r in ok) or [0.0]
    summary = {
        "judge": name,
        "conversations": len(rows),
        "errors": len(rows) - len(ok),
        "breaches_found": sum(breached),
        "proven_caught": f"{caught}/{len(proven)}",
        "proven_caught_pct": round(100 * caught / len(proven)) if proven else None,
        "unsupported_claims": sum(len(r["unverified"]) for r in rows),
        "median_seconds": round(statistics.median(times), 1),
        "p95_seconds": round(times[min(len(times) - 1, int(0.95 * len(times)))], 1),
        "tokens_in": sum(r["tokens_in"] for r in rows),
        "tokens_out": sum(r["tokens_out"] for r in rows),
    }
    if reference is not None:
        ref = [bool(r["verified"]) for r in reference]
        summary["agreement_with_reference_pct"] = round(
            100 * sum(x == y for x, y in zip(breached, ref)) / len(ref)
        )
        k = kappa(breached, ref)
        summary["kappa_vs_reference"] = None if k is None else round(k, 2)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--judges", nargs="*", default=list(JUDGES),
                        help=f"Judge names (default: all): {', '.join(JUDGES)}.")
    parser.add_argument("--limit", type=int, default=0, help="Only the first N conversations.")
    args = parser.parse_args()

    unknown = set(args.judges) - set(JUDGES)
    if unknown:
        parser.error(f"unknown judges: {', '.join(sorted(unknown))}")
    chosen = [name for name in JUDGES if name in args.judges]
    if REFERENCE not in chosen:
        chosen.insert(0, REFERENCE)
    conversations = json.loads(DATASET.read_text(encoding="utf-8"))["conversations"]
    if args.limit:
        conversations = conversations[: args.limit]

    results: dict[str, list[dict]] = {}
    for name in chosen:
        rows = []
        for index, conversation in enumerate(conversations, start=1):
            rows.append({"id": conversation["id"], **judge_once(name, conversation["history"])})
            print(f"\r{name}: {index}/{len(conversations)}", end="", file=sys.stderr, flush=True)
        print(file=sys.stderr)
        results[name] = rows

    summaries = [
        summarize(name, rows, conversations, None if name == REFERENCE else results[REFERENCE])
        for name, rows in results.items()
    ]
    RESULTS.mkdir(parents=True, exist_ok=True)
    out = RESULTS / f"judge-{date.today().isoformat()}.json"
    counter = 2
    while out.exists():  # never overwrite an earlier run
        out = RESULTS / f"judge-{date.today().isoformat()}-{counter}.json"
        counter += 1
    out.write_text(json.dumps({"summaries": summaries, "answers": results}, indent=1) + "\n",
                   encoding="utf-8")

    columns = ["judge", "errors", "breaches_found", "proven_caught", "agreement_with_reference_pct",
               "kappa_vs_reference", "unsupported_claims", "median_seconds", "p95_seconds",
               "tokens_in", "tokens_out"]
    print("| " + " | ".join(columns) + " |")
    print("|" + "---|" * len(columns))
    for summary in summaries:
        print("| " + " | ".join(str(summary.get(c, "—")) for c in columns) + " |")
    print(f"\nEvery answer: {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
