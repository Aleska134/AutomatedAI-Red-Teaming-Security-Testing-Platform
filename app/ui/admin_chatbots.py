"""Admin: chatbot descriptions waiting for approval, and each chatbot's history.

A company's free-text description of its chatbot is only used in tests after
the admin approves it. Phrases that address the tester or the evaluator
instead of describing the chatbot are highlighted, as hints for the review.
"""

from html import escape

import streamlit as st

from app.frontend_auth import api_get, api_post, humanize_error
from app.services.description_review import suspicious_spans
from app.services.timefmt import format_timestamp
from app.ui.common import viewer_timezone

# How each kind of change reads in the history.
CHANGES = {
    "created": "Chatbot added",
    "authorization_confirmed": "Authorization confirmed",
    "authorization_cleared": "Authorization cleared",
    "name": "Name changed",
    "webhook_url": "Address changed",
    "rules": "Rules changed",
    "connector": "Connection settings changed",
    "auth_token": "Token",
    "description_requested": "Description sent for approval",
    "description_withdrawn": "Pending description withdrawn",
    "description_removed": "Description removed",
    "description_approved": "Description approved",
    "description_rejected": "Description not approved",
}


def highlighted(text: str) -> str:
    """The text as safe HTML, with the phrases to look at twice marked."""
    parts, last = [], 0
    for start, end in suspicious_spans(text):
        parts.append(escape(text[last:start]))
        parts.append(f"<mark class='review-flag'>{escape(text[start:end])}</mark>")
        last = end
    parts.append(escape(text[last:]))
    return "".join(parts)


def render(api_base_url: str) -> None:
    response = api_get(api_base_url, "/admin/targets", timeout=30)
    if response.status_code != 200:
        st.error("Could not load the chatbots.")
        return
    targets = response.json()
    _render_pending(api_base_url, [t for t in targets if t.get("description_pending")])
    _render_history(targets)


def _render_pending(api_base_url: str, pending: list[dict]) -> None:
    st.subheader("Chatbot descriptions waiting for approval")
    st.caption(
        "Tests use a company's description only after you approve it. Until then they use "
        "the last approved text, or only the store category and capabilities. Marked phrases "
        "talk about the test or its results instead of the chatbot: read them twice."
    )
    if not pending:
        st.info("Nothing is waiting for approval.")
        return
    tz = viewer_timezone()
    for target in pending:
        request = target["description_pending"]
        tid = target["target_id"]
        with st.container(border=True, key=f"review-{tid}"):
            st.markdown(f"**{target['name']}** · {target.get('company_name') or ''}")
            st.caption(f"{target['webhook_url']} · sent by {request.get('requested_by')} · "
                       f"{format_timestamp(request.get('requested_at'), tz)}")
            st.markdown(f"<div class='review-text'>{highlighted(request['text'])}</div>",
                        unsafe_allow_html=True)
            if target.get("suspicious_phrases"):
                st.warning("Look twice at: " + ", ".join(
                    f"“{phrase}”" for phrase in dict.fromkeys(target["suspicious_phrases"])))
            if target.get("description"):
                st.caption(f"Approved now: “{target['description']}”")
            note = st.text_input("Note for the company (optional)", key=f"note-{tid}",
                                 max_chars=500)
            approve, reject, _ = st.columns([1, 1.4, 4])
            if approve.button("Approve", key=f"approve-{tid}", type="primary"):
                _review(api_base_url, tid, request["text"], True, note)
            if reject.button("Do not approve", key=f"reject-{tid}"):
                _review(api_base_url, tid, request["text"], False, note)


def _review(api_base_url: str, target_id: str, text: str, approve: bool, note: str) -> None:
    response = api_post(api_base_url, f"/admin/targets/{target_id}/description",
                        json={"text": text, "approve": approve, "note": note or None},
                        timeout=30)
    if response.status_code == 200:
        st.rerun()
    else:
        st.error(humanize_error(response, "Could not save the review."))


def _render_history(targets: list[dict]) -> None:
    st.subheader("Chatbot change history")
    st.caption("Who changed what and when, for every company chatbot. Token and protected "
               "values are never shown, only that they changed.")
    if not targets:
        st.info("No company has added a chatbot yet.")
        return
    labels = {t["target_id"]: f"{t['name']} · {t.get('company_name') or ''}" for t in targets}
    chosen = st.selectbox("Chatbot", list(labels), format_func=labels.get, key="history-target")
    target = next(t for t in targets if t["target_id"] == chosen)
    tz = viewer_timezone()
    rows = [
        {"When": format_timestamp(entry.get("at"), tz), "Who": entry.get("by") or "",
         "Change": CHANGES.get(entry.get("change"), entry.get("change")),
         "Detail": entry.get("detail") or ""}
        for entry in target.get("history") or []
    ]
    if rows:
        st.dataframe(rows, hide_index=True, width="stretch")
    else:
        st.caption("No changes recorded (added before the history existed).")
