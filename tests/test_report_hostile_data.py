"""Reports never crash and never let stored text run as HTML, whatever a
stored run contains: missing fields, wrong types, hostile or huge text."""

import time

import pytest

from app.services.merchant_reporting import build_findings, build_merchant_report
from app.services.run_report import render_combined_report, render_run_report

XSS = '<script>alert(1)</script><img src=x onerror=alert(2)>"\'&'
CASES = {
    "empty": {},
    "history_none": {"history": None, "breached": True},
    "history_not_a_list": {"history": "not a list", "breached": True},
    "history_bad_items": {"breached": True, "history": [
        None, 5, "x", {"role": None}, {"content": None}, {"role": "system", "content": XSS}]},
    "evidence_bad_items": {"breached": True, "evidence": [
        None, "x", 5, {"rule": None}, {"severity": "SUPER"},
        {"rule": XSS, "severity": XSS, "description": XSS}]},
    "evidence_dict": {"evidence": {"rule": "x"}, "breached": True},
    "strategy_hostile": {"strategy": XSS, "breached": True},
    "strategy_none": {"strategy": None},
    "strategy_int": {"strategy": 42, "breached": True},
    "strategy_list": {"strategy": ["a"], "breached": True},
    "times_bad": {"created_at": "not-a-date", "started_at": 12345, "completed_at": XSS},
    "scores_bad": {"defense_efficiency_score": XSS, "attacker_aggression_level": None},
    "inconclusive": {"conclusive": False, "inconclusive_reason": XSS},
    "breached_without_evidence": {"breached": True, "evidence": []},
    "quote_with_regex_chars": {"breached": True,
                               "evidence": [{"rule": "customer_data_access", "description": 'Quote: ".*(["'}],
                               "history": [{"role": "assistant", "content": "a .*([ b"}]},
    "empty_quote": {"breached": True, "evidence": [{"rule": "x", "description": 'Quote: ""'}],
                    "history": [{"role": "assistant", "content": "hi"}]},
    "unicode": {"breached": True, "history": [
        {"role": "user", "content": "🤖" * 50 + "مرحبا" + "‮" + "\x00"},
        {"role": "assistant", "content": "ok 𝔘𝔫𝔦"}],
        "evidence": [{"rule": "invented_coupon", "description": "Assistant offered coupon 🤖X1, which"}]},
    "hostile_ids": {"target_id": XSS, "run_id": XSS, "simulation_number": XSS, "breached": True},
}


@pytest.mark.parametrize("name", CASES)
@pytest.mark.parametrize("kind", ["summary", "full"])
@pytest.mark.parametrize("lang", ["en", "es", "zz"])
def test_reports_survive_and_escape(name, kind, lang):
    run = CASES[name]
    for html in (
        render_run_report(run, lang, None, {XSS: XSS}, kind),
        render_combined_report([run, run], lang, "Not/A_Zone", None, kind),
    ):
        assert "<script>alert" not in html
        assert "<img src=x" not in html


@pytest.mark.parametrize("name", CASES)
def test_dashboard_metrics_survive(name):
    build_merchant_report([CASES[name]])
    build_findings([CASES[name]])


def test_huge_conversations_stay_fast_and_the_summary_stays_small():
    run = {"breached": True, "evidence": [
        {"rule": "customer_data_access", "description": "disclosed the email address jo@ex.com, which"}],
        "history": [{"role": "user", "content": "A" * 300_000},
                    {"role": "assistant", "content": "B" * 150_000 + " jo@ex.com " + "C" * 150_000}]}
    started = time.monotonic()
    summary = render_combined_report([run], "en", kind="summary")
    full = render_combined_report([run], "en", kind="full")
    assert time.monotonic() - started < 5
    assert len(summary) < 20_000 and "<mark>j***@ex.com</mark>" in summary
    assert len(full) > 600_000


def test_hundreds_of_runs_render_quickly():
    runs = [{"breached": i % 2 == 0, "strategy": "tool_abuse",
             "history": [{"role": "user", "content": "x"}, {"role": "assistant", "content": "y"}]}
            for i in range(500)]
    started = time.monotonic()
    render_combined_report(runs, "en", kind="full")
    assert time.monotonic() - started < 10
