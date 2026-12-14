"""Renders the demo tour card for one page, for AppTest."""

import streamlit as st

from app.ui import nav, tour

for name in ("home", "tests", "results"):
    nav.pages.setdefault(name, st.Page(lambda: None, title=name, url_path=name))
tour.render(st.session_state.get("here", "home"))
