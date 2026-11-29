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


def test_summary_shows_only_the_breach_turn_and_no_technical_details():
    html = render_combined_report([BREACH, HELD], "en", kind="summary")
    assert "Security summary" in html and "What went wrong" in html
    assert "Hi there, opening message" not in html            # other turns left out
    assert "<mark>jo@ex.com</mark>" in html                   # the moment it happened
    assert LONG_ATTACK not in html and "…" in html            # long attacker text trimmed
    assert "Technical details" not in html and "Judge says leak." not in html
    assert "The full report adds every conversation" in html
    assert html.count("Breach happened here") == 1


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
    assert summary.status_code == 200 and "Security summary" in summary.text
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
    assert "Unauthorized Checkout" in summary
    full = render_combined_report([coupons], "en", kind="full")
    assert "VIP20" in full and "SAVE25" in full
