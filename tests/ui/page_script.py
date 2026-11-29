"""Renders one dashboard page for AppTest; the test patches the API helpers."""

import streamlit as st

from app.ui import home, logs, nav, results, run_tests

for name in ("tests", "results", "help", "chatbots"):
    nav.pages.setdefault(name, st.Page(lambda: None, title=name, url_path=name))
page = {"home": home, "tests": run_tests, "results": results, "logs": logs}[st.session_state["page"]]
page.render(st.session_state.get("sims", []))
