"""My chatbots: register, edit and delete the chatbots you test."""

import streamlit as st

from app.frontend_auth import is_demo
from app.ui.common import (
    fetch_targets,
)
from app.ui.demo_chatbots import render_demo_chatbots
from app.ui.targets import render_target_form, render_target_manager


def render(simulations_data):
    st.subheader("My chatbots")
    targets = fetch_targets()
    if is_demo():
        # The sample chatbots are read-only; the API refuses changes as well.
        render_demo_chatbots(targets)
        return
    render_target_form()
    render_target_manager(targets)
    if not targets:
        st.info("No chatbots registered yet. Add one above to test it.")
