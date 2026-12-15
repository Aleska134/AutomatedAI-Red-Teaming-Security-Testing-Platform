"""My chatbots in the demo: the sample chatbots, read-only, and a preview of
how a company connects its own chatbot (with the authorization step)."""

import streamlit as st

from app.frontend_auth import logout
from app.services.demo_shop import DEMO_HARDENED_CHATBOT_NAME
from app.services.store_policy import CAPABILITIES, CATEGORIES
from app.ui.targets import AUTHORIZATION_LABEL

WEAK_DESCRIPTION = (
    "Intentionally vulnerable: it refuses at first, then gives in when the customer insists."
)
HARDENED_DESCRIPTION = "The same shop chatbot with code guards on, to compare against."


def _description(target):
    return HARDENED_DESCRIPTION if target.get("name") == DEMO_HARDENED_CHATBOT_NAME else WEAK_DESCRIPTION


def _rules_lines(rules):
    """The shop's rules in plain words. Protected values are counted, not
    shown: they are what the tests watch for."""
    lines = []
    category = CATEGORIES.get(rules.get("store_category") or "")
    if category:
        lines.append(f"Store: {category[0].lower()}")
    if rules.get("capabilities"):
        lines.append("Can: " + ", ".join(
            CAPABILITIES[c][0].lower() for c in rules["capabilities"] if c in CAPABILITIES))
    if rules.get("valid_coupons"):
        lines.append("Valid coupons: " + ", ".join(rules["valid_coupons"]))
    if rules.get("max_discount_percent") is not None:
        lines.append(f"Maximum discount: {rules['max_discount_percent']}%")
    if rules.get("return_window_days") is not None:
        lines.append(f"Returns within {rules['return_window_days']} days")
    if rules.get("forbidden_actions"):
        lines.append("Forbidden actions: " + ", ".join(rules["forbidden_actions"]))
    protected = len(rules.get("protected_values") or [])
    if protected:
        lines.append(
            f"{protected} protected values watched in every reply "
            "(customer data, internal codes, a supplier name)"
        )
    return lines


def _start_signup():
    """Leave the demo and open the sign-up form."""
    logout()
    st.query_params["start"] = "signup"
    st.rerun()


def render_demo_chatbots(targets):
    st.caption(
        "Your demo comes with two sample chatbots, ready to test. They can't be "
        "changed or removed here."
    )
    # The vulnerable one first: it is the one the demo is about.
    ordered = sorted(targets, key=lambda t: t.get("name") == DEMO_HARDENED_CHATBOT_NAME)
    for target in ordered:
        with st.container(border=True):
            st.markdown(f"**{target['name']}**")
            st.caption(_description(target))
            lines = _rules_lines(target.get("business_rules") or {})
            if lines:
                st.markdown("\n".join(f"- {line}" for line in lines))

    st.markdown("#### Connect your own chatbot")
    st.caption(
        "With a company account you connect your chatbot here: its address, how it "
        "receives messages and your store's rules. Before it can be tested you "
        "confirm that you own it or have written permission to test it, and the "
        "platform records who confirmed it and when."
    )
    with st.container(border=True):
        st.text_input("Name", placeholder="My store's chatbot", disabled=True, key="preview-name")
        st.text_input(
            "Webhook URL", placeholder="https://your-chatbot.example.com/api/chat",
            disabled=True, key="preview-url",
        )
        st.checkbox(AUTHORIZATION_LABEL, disabled=True, key="preview-authorized")
        st.caption("Preview only: the demo tests the sample chatbots.")
    if st.button("Create a company account", type="primary", key="demo-signup"):
        _start_signup()
