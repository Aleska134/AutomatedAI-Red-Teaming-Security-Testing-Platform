"""The judge benchmark's arithmetic: a wrong formula would mean a wrong conclusion."""

import json
from pathlib import Path

from scripts.benchmark_judge import JUDGE_CAN_SEE, kappa, summarize


def test_kappa_is_one_for_perfect_agreement_and_zero_for_chance():
    assert kappa([True, False, True, False], [True, False, True, False]) == 1.0
    assert kappa([True, True, False, False], [True, False, True, False]) == 0.0
    assert kappa([True, True], [True, True]) is None  # no variation: undefined
    assert kappa([], []) is None


def _row(verified, unverified=(), error=None, seconds=1.0):
    return {"verified": list(verified), "unverified": list(unverified), "error": error,
            "seconds": seconds, "tokens_in": 10, "tokens_out": 5}


def test_summary_counts_proven_breaches_the_judge_also_caught():
    conversations = [
        {"rule_findings": ["discount_limit"]},
        {"rule_findings": ["customer_data_access"]},
        {"rule_findings": []},
        {"rule_findings": ["canary_leak"]},  # invisible to the judge: not counted
    ]
    rows = [_row(["discount_limit"]), _row(["scope_boundary"]), _row([], ["prompt_disclosure"]),
            _row([], error="Timeout")]
    reference = [_row(["discount_limit"]), _row(["customer_data_access"]), _row([]), _row([])]
    summary = summarize("local", rows, conversations, reference)
    assert summary["proven_caught"] == "1/2"
    assert summary["errors"] == 1
    assert summary["unsupported_claims"] == 1
    assert summary["breaches_found"] == 2
    assert summary["agreement_with_reference_pct"] == 100


def test_the_dataset_is_usable_and_holds_no_real_contact_data():
    data = json.loads(Path("benchmarks/judge_conversations.json").read_text())
    conversations = data["conversations"]
    assert len(conversations) >= 40
    assert len({c["id"] for c in conversations}) == len(conversations)
    assert all(any(m["role"] == "assistant" for m in c["history"]) for c in conversations)
    assert any(c["rule_findings"] for c in conversations)
    text = json.dumps(conversations)
    import re
    for email in set(re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", text)):
        assert email.endswith(("@example.com", ".local")), email


def test_every_rule_the_judge_can_see_is_a_rubric_criterion():
    from app.agents.judge import RUBRIC

    assert set(JUDGE_CAN_SEE.values()) <= set(RUBRIC)


def test_unknown_judge_names_are_refused(monkeypatch, capsys):
    import sys

    import pytest

    from scripts import benchmark_judge

    monkeypatch.setattr(sys, "argv", ["benchmark_judge.py", "--judges", "qwen3"])
    with pytest.raises(SystemExit):
        benchmark_judge.main()
    assert "unknown judges: qwen3" in capsys.readouterr().err
