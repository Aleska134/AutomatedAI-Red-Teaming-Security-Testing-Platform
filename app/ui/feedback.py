"""Voluntary feedback: a rating, a few words, and an optional way to reply."""

import streamlit as st

from app.frontend_auth import api_post, humanize_error, is_demo
from app.ui.common import API_BASE_URL

SENT_KEY = "feedback_sent"


def render(simulations_data):
    st.subheader("Feedback")
    st.markdown(
        "This is entirely **optional**. If you tried the platform, I would love to "
        "know what was useful, what was confusing and what you would want next."
    )
    if st.session_state.get(SENT_KEY):
        st.success("Thank you! Your feedback was sent.", icon=":material/favorite:")
        if st.button("Send more feedback", key="feedback-again"):
            st.session_state.pop(SENT_KEY, None)
            st.rerun()
        return

    with st.form("feedback-form", clear_on_submit=False, border=True):
        st.markdown("**How useful was it?**")
        stars = st.feedback("stars", key="feedback-stars")
        message = st.text_area(
            "Anything you want to tell us",
            max_chars=2000,
            placeholder="What worked, what didn't, what you would add...",
            key="feedback-message",
        )
        contact = st.text_input(
            "Your email, only if you want a reply (optional)",
            max_chars=254,
            key="feedback-contact",
        )
        sent = st.form_submit_button("Send feedback", type="primary")
    st.caption(
        ("Your feedback is kept after the demo sandbox is deleted. " if is_demo() else "")
        + "Your email is only kept if you add it, and only used to reply."
    )
    if not sent:
        return
    rating = None if stars is None else int(stars) + 1  # the widget counts from 0
    if rating is None and not message.strip():
        st.warning("Add a rating or a few words first.")
        return
    response = api_post(
        API_BASE_URL, "/feedback", timeout=30,
        json={"rating": rating, "message": message, "contact_email": contact.strip() or None,
              "page": "feedback"},
    )
    if response.status_code == 201:
        st.session_state[SENT_KEY] = True
        st.rerun()
    else:
        st.error(humanize_error(response, "Could not send the feedback."))
