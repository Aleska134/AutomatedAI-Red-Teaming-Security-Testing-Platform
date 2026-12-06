"""Renders one dashboard page for AppTest; the test patches the API helpers."""

import streamlit as st

from app.ui import feedback, home, logs, my_chatbots, nav, results, run_tests

for name in ("tests", "results", "help", "chatbots"):
    nav.pages.setdefault(name, st.Page(lambda: None, title=name, url_path=name))
page = {"home": home, "tests": run_tests, "results": results, "logs": logs, "chatbots": my_chatbots,
        "feedback": feedback}[st.session_state["page"]]
page.render(st.session_state.get("sims", []))
