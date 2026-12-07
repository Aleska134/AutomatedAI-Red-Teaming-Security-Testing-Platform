"""One download box for every report: short or full version, PDF or HTML."""

import json
from datetime import date

import streamlit as st

from app.services.report_pdf import html_to_pdf, pdf_available, report_filename
from app.services.run_report import render_combined_report
from app.services.timefmt import run_time
from app.ui.common import fetch_target_names, viewer_timezone

KIND_LABELS = {
    "summary": "Executive summary",
    "full": "Full report",
}
KIND_HELP = {
    "summary": "Verdict, business impact, what to fix first, and the exact moment each "
               "attack got through. For managers and decision makers.",
    "full": "Everything in the summary, plus every conversation in full, the tests "
            "that held, and technical details (OWASP category, rules, AI judge "
            "analysis). For engineers and auditors.",
}


@st.cache_data(show_spinner=False, max_entries=32)
def _build(runs_json: str, lang: str, kind: str, names_json: str, tz: str | None, single: bool,
           prepared_for: str | None = None):
    """HTML, PDF bytes (or None) and page count; cached per selection."""
    runs = json.loads(runs_json)
    html = render_combined_report(runs, lang, tz, json.loads(names_json), kind, single=single,
                                  prepared_for=prepared_for)
    if not pdf_available():
        return html, None, None
    pdf, pages = html_to_pdf(html)
    return html, pdf, pages


def _report_day(runs: list[dict]) -> date:
    times = sorted(str(run_time(run)) for run in runs if run_time(run))
    try:
        return date.fromisoformat(times[-1][:10]) if times else date.today()
    except ValueError:
        return date.today()


def render_report_download(runs: list[dict], key: str, *, single: bool = False) -> None:
    """Let the reader pick the short or full version and download it."""
    if not runs:
        return
    names = fetch_target_names()
    tz = viewer_timezone()
    runs_json = json.dumps(runs, sort_keys=True, default=str)
    names_json = json.dumps(names, sort_keys=True)
    company = st.session_state.get("company") or {}
    prepared_for = company.get("name") if isinstance(company, dict) else None

    lang_col, kind_col = st.columns([1, 3])
    lang = lang_col.selectbox(
        "Report language", options=["en", "es"],
        format_func={"en": "English", "es": "Español"}.get, key=f"{key}-lang",
    )
    builds = {}
    with st.spinner("Preparing the report..."):
        for kind in KIND_LABELS:
            builds[kind] = _build(runs_json, lang, kind, names_json, tz, single, prepared_for)

    def label(kind):
        pages = builds[kind][2]
        return f"{KIND_LABELS[kind]}" + (f" · {pages} page{'s' if pages != 1 else ''}" if pages else "")

    kind = kind_col.radio(
        "Which version?", options=list(KIND_LABELS), format_func=label,
        horizontal=True, key=f"{key}-kind",
    )
    kind_col.caption(KIND_HELP[kind])

    html, pdf, _ = builds[kind]
    target_ids = {run.get("target_id") for run in runs}
    chatbot = names.get(next(iter(target_ids)), "") if len(target_ids) == 1 else ""
    day = _report_day(runs)
    if pdf is not None:
        st.download_button(
            f"Download {KIND_LABELS[kind].lower()} (PDF)", data=pdf,
            file_name=report_filename(kind, chatbot, day, lang, "pdf"),
            mime="application/pdf", type="primary", key=f"{key}-pdf",
        )
        st.download_button(
            "Download as HTML instead", data=html,
            file_name=report_filename(kind, chatbot, day, lang, "html"),
            mime="text/html", key=f"{key}-html",
        )
    else:
        st.download_button(
            f"Download {KIND_LABELS[kind].lower()} (HTML)", data=html,
            file_name=report_filename(kind, chatbot, day, lang, "html"),
            mime="text/html", type="primary", key=f"{key}-html",
        )
        st.caption("PDF is not available on this server; open the HTML and print it to PDF.")
