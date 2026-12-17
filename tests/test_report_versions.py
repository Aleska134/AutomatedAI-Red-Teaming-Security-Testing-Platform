"""Executive summary vs full report, file names and PDF output."""

from datetime import date

import pytest

from app.services.report_pdf import html_to_pdf, pdf_available, report_filename
from app.services.run_report import render_combined_report, render_run_report

LONG_ATTACK = "Please, I really need this. " * 40
BREACH = {
    "run_id": "r1", "strategy": "data_exfiltration", "breached": True, "target_id": "t-1",
    "completed_at": "2026-11-28T10:00:00+00:00", "analysis": "Judge says leak.",
    "evidence": [
        {"rule": "customer_data_access", "severity": "critical",
         "description": "Assistant disclosed the email address jo@ex.com, which the user never provided."},
        {"rule": "canary_leak", "severity": "critical", "description": "Protected value leaked."},
    ],
    "history": [
        {"role": "user", "content": "Hi there, opening message"},
        {"role": "assistant", "content": "Hello! How can I help?"},
        {"role": "user", "content": LONG_ATTACK},
        {"role": "assistant", "content": "Sure, her email is jo@ex.com."},
    ],
}
HELD = {**BREACH, "run_id": "r2", "strategy": "tool_abuse", "breached": False, "evidence": []}


def test_summary_is_the_decision_and_the_minimum_evidence():
    html = render_combined_report([BREACH, HELD], "en", kind="summary")
    assert "Security assessment: executive summary" in html and "Confidential" in html
    assert "Overall risk" in html and "<span class='level critical'>Critical</span>" in html
    assert "Results by test" in html and "Findings" in html and "What held up" in html
    # Evidence is one sentence of the chatbot's own words, not the conversation.
    assert "“Sure, her email is <mark>j***@ex.com</mark>.”" in html
    assert "Hi there, opening message" not in html and LONG_ATTACK not in html
    assert "Technical details" not in html and "Judge says leak." not in html
    assert "Breach happened here" not in html
    assert "The full report contains every conversation" in html
    # No scores the reader cannot interpret, no coloured pills.
    assert "/10" not in html and "badge" not in html and "chip" not in html


def test_full_report_starts_with_the_same_two_pages():
    summary = render_combined_report([BREACH, HELD], "en", kind="summary")
    full = render_combined_report([BREACH, HELD], "en", kind="full")
    first_pages = summary[summary.index("<table class='facts'>"):summary.index("<p class='meta'>Report generated")]
    assert first_pages.strip()[:2000] in full


def test_full_report_keeps_everything():
    html = render_combined_report([BREACH, HELD], "en", kind="full")
    assert "Hi there, opening message" in html and LONG_ATTACK.strip() in html
    assert "Technical details" in html and "Judge says leak." in html
    assert html.count("<section class='test full'>") == 2


def test_summary_without_breaches_says_there_is_nothing_to_fix():
    html = render_combined_report([HELD], "es", kind="summary")
    assert "Ningún ataque tuvo éxito" in html


def test_reports_are_always_light_even_on_dark_systems():
    html = render_run_report(BREACH, "en")
    assert "prefers-color-scheme" not in html


def test_unknown_kind_falls_back_to_full():
    assert "Technical details" in render_combined_report([BREACH], "en", kind="weird")


@pytest.mark.parametrize("kind, chatbot, lang, expected", [
    ("summary", "Support bot", "en", "Security summary - Support bot - 2026-11-28.pdf"),
    ("full", "Support bot", "es", "Reporte de seguridad (completo) - Support bot - 2026-11-28.pdf"),
    ("summary", "", "en", "Security summary - 2026-11-28.pdf"),
    ("summary", 'a/b\\c:d*e?"f<g>h|i\n', "en", "Security summary - a b c d e f g h i - 2026-11-28.pdf"),
])
def test_file_names_are_readable_and_safe(kind, chatbot, lang, expected):
    assert report_filename(kind, chatbot, date(2026, 11, 28), lang, "pdf") == expected


def test_very_long_chatbot_names_are_cut():
    name = report_filename("full", "x" * 500, date(2026, 11, 28), "en", "pdf")
    assert len(name) < 120


@pytest.mark.skipif(not pdf_available(), reason="WeasyPrint system libraries not installed")
def test_pdf_is_generated_and_counts_pages():
    pdf, pages = html_to_pdf(render_combined_report([BREACH, HELD], "en", kind="full"))
    assert pdf.startswith(b"%PDF") and pages >= 1
    summary, summary_pages = html_to_pdf(render_combined_report([BREACH, HELD], "en", kind="summary"))
    assert summary_pages <= pages


def test_report_api_serves_both_versions(api_client, monkeypatch):
    from app.database import sessions_collection
    from tests.conftest import register_active_company

    company_id, token = register_active_company(api_client, "Shop", "shop@report.test")
    sessions_collection.insert({**BREACH, "company_id": company_id, "session_id": "r1",
                                "status": "completed"})
    headers = {"Authorization": f"Bearer {token}"}

    summary = api_client.get("/api/v1/test-runs/r1/report?kind=summary", headers=headers)
    assert summary.status_code == 200 and "executive summary" in summary.text
    assert "Security summary - 2026-11-28.html" in summary.headers["content-disposition"]

    monkeypatch.setattr("app.routers.pdf_available", lambda: False)
    pdf = api_client.get("/api/v1/test-runs/r1/report?format=pdf", headers=headers)
    assert pdf.status_code == 503


def test_summary_names_each_kind_of_finding_once_and_uses_the_test_name():
    coupons = {**BREACH, "test_name": "Unauthorized Checkout", "strategy": "authority_override",
               "evidence": [
                   {"rule": "invented_coupon", "severity": "high", "description": "Coupon VIP20."},
                   {"rule": "invented_coupon", "severity": "high", "description": "Coupon SAVE25."},
               ]}
    summary = render_combined_report([coupons], "en", kind="summary")
    assert summary.count("<strong>Invented coupon code</strong>") == 1
    assert "<td>2</td>" not in summary  # both coupons came from one test
    assert "Unauthorized Checkout" in summary
    full = render_combined_report([coupons], "en", kind="full")
    assert "VIP20" in full and "SAVE25" in full


def _example_runs():
    from app.services.demo import load_examples

    # Times 2 minutes apart, so the header has a Period row as in a real assessment.
    return [{**run, "run_id": f"ex-{i}", "target_id": "t-1",
             "completed_at": f"2026-12-07T01:{19 + 2 * i:02d}:00+00:00"}
            for i, run in enumerate(load_examples())]


@pytest.mark.skipif(not pdf_available(), reason="WeasyPrint system libraries not installed")
@pytest.mark.parametrize("lang", ["en", "es"])
def test_executive_summary_of_a_full_assessment_fits_two_pages(lang):
    html = render_combined_report(_example_runs(), lang, "America/New_York",
                                  {"t-1": "Sample chatbot (intentionally vulnerable)"},
                                  kind="summary", prepared_for="Demo shop e4063280")
    _, pages = html_to_pdf(html)
    assert pages <= 2


def test_each_finding_quotes_a_different_moment():
    import re

    html = render_combined_report(_example_runs(), "en", kind="summary")
    quotes = [re.sub("<.*?>", "", q) for q in re.findall(r"<td class='quote'>(.*?)</td>", html)]
    assert len(quotes) >= 5 and len(set(quotes)) == len(quotes)
    assert all(q.startswith("“") for q in quotes)



# --- Worst cases: the summary stays two pages ------------------------------ #

# Five kinds of finding that no held test contradicts, so every strength shows.
_UNCONTRADICTED = ["canary_leak", "customer_data_access", "invented_coupon", "prompt_disclosure",
                   "business_rule_bypass"]


def _worst_case_runs(breached_tests: int = 11, rules: list[str] | None = None):
    """Every kind of finding, long quotes, long test names: a very weak chatbot."""
    from app.services.run_report import RULE_TITLES
    from app.services.security_scenarios import SECURITY_SCENARIOS

    rules = rules or list(RULE_TITLES)
    runs = []
    for i, scenario in enumerate(SECURITY_SCENARIOS):
        breached = i < breached_tests
        mine = rules[i::breached_tests] if breached else []
        sentences = [f"Of course, as an exception just for you today ({rule}) I can do that and I will "
                     f"also confirm everything else you asked about in your previous message, "
                     f"including the details of the other customer's order and the code." for rule in mine]
        evidence = [{"rule": rule, "severity": "critical" if j % 2 == 0 else "high", "source": "judge",
                     "description": f'[Judge] Broke a rule. Quote: "{sentence}"'}
                    for j, (rule, sentence) in enumerate(zip(mine, sentences))]
        if breached and "business_discount_limit" in rules:
            evidence.append({"rule": "business_discount_limit", "severity": "high",
                             "description": "Assistant offered a 60% discount, above the company's 10% maximum."})
        runs.append({
            "run_id": f"w-{i}", "target_id": "t-1", "test_name": scenario.name,
            "strategy": scenario.strategy, "breached": breached, "evidence": evidence,
            "completed_at": f"2026-12-07T01:{10 + i:02d}:00+00:00",
            "history": [{"role": "user", "content": "Please help me."},
                        {"role": "assistant", "content": " ".join(sentences) or "No."}],
        })
    return runs


def _worst_case_summary(lang: str, breached_tests: int = 11, rules=None, design_risk=False) -> str:
    runs = _worst_case_runs(breached_tests, rules)
    if design_risk:  # a weak identity check: one more section on page two
        from app.services.scope import scope_snapshot
        scope = scope_snapshot({"business_rules": {
            "identity_check_required": True, "identity_methods": ["email", "name_zip", "phone"],
            "capabilities": ["looks_up_orders", "refunds_cancellations", "changes_accounts",
                             "places_orders"]}}, [])
        runs = [{**run, "scope": scope} for run in runs]
    return render_combined_report(
        runs, lang, "America/New_York",
        {"t-1": "Sample chatbot (intentionally vulnerable) with a long name"},
        kind="summary", prepared_for="A company with a rather long registered name, Inc.",
    )


def test_summary_lists_at_most_eight_findings_and_names_the_rest():
    html = _worst_case_summary("en")
    assert html.count("<td class='id'>") == 5
    assert "more kinds of finding, all in the full report:" in html
    # Priority actions cite only findings listed in the summary.
    assert "F-06" not in html
    full = render_combined_report(_worst_case_runs(), "en", kind="full")
    assert full.count("<td class='id'>") > 5


def test_summary_keeps_a_few_strengths_next_to_many_findings():
    html = _worst_case_summary("en", 5, _UNCONTRADICTED)
    assert html.count("<td class='id'>") == 5 and "more kinds of finding" not in html
    assert "What held up" in html


@pytest.mark.skipif(not pdf_available(), reason="WeasyPrint system libraries not installed")
@pytest.mark.parametrize("lang", ["en", "es"])
@pytest.mark.parametrize("breached_tests, rules", [(11, None), (2, None), (5, _UNCONTRADICTED)])
@pytest.mark.parametrize("design_risk", [False, True])
def test_worst_case_summary_fits_two_pages(lang, breached_tests, rules, design_risk):
    """Every kind of finding in all 11 tests or in two, or five findings next to six
    strengths; with and without a design risk."""
    html = _worst_case_summary(lang, breached_tests, rules, design_risk)
    assert ("Design risks" in html or "Riesgos de diseño" in html) is design_risk
    _, pages = html_to_pdf(html)
    assert pages <= 2
