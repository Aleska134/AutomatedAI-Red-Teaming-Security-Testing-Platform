"""The dashboard must survive malformed stored runs: missing fields, wrong
types, absurd values and hostile text. Each page renders without crashing."""

import pytest

from tests.test_ui_pages import _render

XSS = "<script>alert(1)</script>"
BAD_RUNS = [
    {},
    {"run_id": "a"},
    {"run_id": "b", "session_id": "b", "status": "completed", "strategy": None, "breached": None,
     "evidence": None, "history": None},
    {"run_id": "c", "session_id": "c", "status": "completed", "strategy": XSS, "breached": "yes",
     "evidence": "oops", "history": "nope", "simulation_number": "NaN", "created_at": "garbage",
     "completed_at": None, "defense_efficiency_score": "high", "attacker_aggression_level": [],
     "target_id": XSS, "analysis": XSS},
    {"run_id": "d", "session_id": "d", "status": "failed", "error": XSS, "strategy": "tool_abuse",
     "created_at": "2026-11-28T10:00:00+00:00"},
    {"run_id": "e", "session_id": "e", "status": "completed", "strategy": "data_exfiltration",
     "breached": True, "simulation_number": 10**12, "evidence": [{"rule": "x"}, None, 5],
     "history": [{"role": "user", "content": "🤖" * 2000}],
     "created_at": "2026-11-28T10:00:00+00:00", "completed_at": "2026-11-28T09:00:00+00:00",
     "deterministic_breach": "maybe", "attack_vector_keywords": None, "defense_outcomes": "x",
     "tool_events": {"a": 1}, "confidence_score": "z"},
]


@pytest.mark.parametrize("page", ["home", "results", "logs", "tests"])
def test_pages_survive_malformed_runs(page):
    _render(page, BAD_RUNS)


@pytest.mark.parametrize("index", range(len(BAD_RUNS)))
@pytest.mark.parametrize("page", ["home", "results", "logs"])
def test_pages_survive_each_malformed_run_alone(page, index):
    _render(page, [BAD_RUNS[index]])


def test_run_tests_report_box_survives_malformed_runs():
    _render("tests", BAD_RUNS, last_manual_test={
        "scenario_count": 2, "breached_count": 1, "error_count": 1,
        "per_test": [{"name": XSS, "outcome": "WEIRD"}, {"name": "x", "outcome": "ERROR", "error": XSS}],
        "run_ids": [r.get("run_id") for r in BAD_RUNS],
    })
