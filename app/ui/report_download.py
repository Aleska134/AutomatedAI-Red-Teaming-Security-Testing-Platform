"""One download box for every report: short or full version, PDF or HTML."""

import json
from datetime import date

import streamlit as st

from app.services.compare_report import render_comparison_report
from app.services.report_pdf import html_to_pdf, pdf_available, report_filename
from app.services.run_report import render_combined_report
from app.services.timefmt import run_time
from app.ui import tour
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
    """Both versions side by side, each with its own download buttons."""
    if not runs:
        return
    names = fetch_target_names()
    tz = viewer_timezone()
    runs_json = json.dumps(runs, sort_keys=True, default=str)
    names_json = json.dumps(names, sort_keys=True)
    company = st.session_state.get("company") or {}
    prepared_for = company.get("name") if isinstance(company, dict) else None

    lang = st.columns([1, 3])[0].selectbox(
        "Report language", options=["en", "es"],
        format_func={"en": "English", "es": "Español"}.get, key=f"{key}-lang",
    )
    builds = {}
    with st.spinner("Preparing the report..."):
        for kind in KIND_LABELS:
            builds[kind] = _build(runs_json, lang, kind, names_json, tz, single, prepared_for)

    target_ids = {run.get("target_id") for run in runs}
    chatbot = names.get(next(iter(target_ids)), "") if len(target_ids) == 1 else ""
    day = _report_day(runs)
    # One button per version, each holding its own file. A version picker with a
    # single button needed a rerun to swap the file, and a click before it
    # finished downloaded the summary even with "Full report" selected.
    # The demo tour waits for a download; only then does a click rerun the page.
    on_click = tour.on_download if tour.listening("download") else "ignore"
    columns = st.columns(len(KIND_LABELS))
    for column, kind in zip(columns, KIND_LABELS):
        html, pdf, pages = builds[kind]
        # Same height for both cards, with the buttons at the bottom of each, so
        # they line up whatever the length of the description.
        with column.container(border=True, height="stretch"):
            size = f" · {pages} page{'s' if pages != 1 else ''}" if pages else ""
            st.markdown(f"**{KIND_LABELS[kind]}**{size}")
            st.caption(KIND_HELP[kind])
            st.space("stretch")
            if pdf is not None:
                st.download_button(
                    "Download PDF", data=pdf,
                    file_name=report_filename(kind, chatbot, day, lang, "pdf"),
                    mime="application/pdf", type="primary" if kind == "summary" else "secondary",
                    key=f"{key}-{kind}-pdf", on_click=on_click, width="stretch",
                )
            st.download_button(
                "Download HTML" if pdf is not None else "Download (HTML)", data=html,
                file_name=report_filename(kind, chatbot, day, lang, "html"),
                mime="text/html", key=f"{key}-{kind}-html", on_click=on_click,
                width="stretch", type="tertiary" if pdf is not None else "primary",
            )
    if builds["summary"][1] is None:
        st.caption("PDF is not available on this server; open the HTML and print it to PDF.")


COMPARISON_KINDS = {
    "summary": ("Executive summary",
                "The result, test by test, and the failing chatbot's own words where the "
                "two differ. For managers and decision makers.",
                "comparison_summary"),
    "full": ("Full report",
             "Everything in the summary, plus both conversations for every test both "
             "chatbots were given. For engineers and auditors.",
             "comparison"),
}


@st.cache_data(show_spinner=False, max_entries=16)
def _build_comparison(runs_json: str, target_a, target_b, lang: str, names_json: str,
                      tz: str | None, prepared_for: str | None, kind: str = "full"):
    html = render_comparison_report(json.loads(runs_json), target_a, target_b, lang, tz,
                                    json.loads(names_json), prepared_for, kind=kind)
    if not pdf_available():
        return html, None, None
    pdf, pages = html_to_pdf(html)
    return html, pdf, pages


def render_comparison_download(runs: list[dict], target_a, target_b, key: str) -> None:
    """The comparison as documents: a short summary and the full report with every
    conversation, each as PDF or HTML."""
    names = fetch_target_names()
    pair = [r for r in runs if r.get("target_id") in (target_a, target_b)]
    if not pair:
        return
    company = st.session_state.get("company") or {}
    prepared_for = company.get("name") if isinstance(company, dict) else None
    st.markdown("**Comparison report**")
    lang = st.columns([1, 3])[0].selectbox(
        "Report language", ["en", "es"], key=f"{key}-lang",
        format_func={"en": "English", "es": "Español"}.get,
    )
    runs_json = json.dumps(pair, sort_keys=True, default=str)
    names_json = json.dumps(names, sort_keys=True)
    with st.spinner("Preparing the comparison..."):
        builds = {
            kind: _build_comparison(runs_json, target_a, target_b, lang, names_json,
                                    viewer_timezone(), prepared_for, kind)
            for kind in COMPARISON_KINDS
        }
    label = " vs ".join(names.get(t, "") or "" for t in (target_a, target_b)).strip()
    day = _report_day(pair)
    for column, (kind, (title, help_text, file_kind)) in zip(
        st.columns(len(COMPARISON_KINDS)), COMPARISON_KINDS.items()
    ):
        html, pdf, pages = builds[kind]
        with column.container(border=True, height="stretch"):
            size = f" · {pages} page{'s' if pages != 1 else ''}" if pages else ""
            st.markdown(f"**{title}**{size}")
            st.caption(help_text)
            st.space("stretch")
            if pdf is not None:
                st.download_button(
                    "Download PDF", data=pdf,
                    file_name=report_filename(file_kind, label, day, lang, "pdf"),
                    mime="application/pdf", key=f"{key}-{kind}-pdf", on_click="ignore",
                    type="primary" if kind == "summary" else "secondary", width="stretch",
                )
            st.download_button(
                "Download HTML" if pdf is not None else "Download (HTML)", data=html,
                file_name=report_filename(file_kind, label, day, lang, "html"),
                mime="text/html", key=f"{key}-{kind}-html", on_click="ignore",
                width="stretch", type="tertiary" if pdf is not None else "primary",
            )
