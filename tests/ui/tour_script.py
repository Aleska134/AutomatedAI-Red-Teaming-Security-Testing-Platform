"""Renders the demo tour panel for one page, for AppTest, plus any markers asked for."""

import streamlit as st

from app.ui import nav, tour

for name in ("home", "tests", "results"):
    nav.pages.setdefault(name, st.Page(lambda: None, title=name, url_path=name))
tour.render(st.session_state.get("here", "home"))
for name in st.session_state.get("markers", ()):
    tour.marker(name)
st.session_state["results_tab"] = tour.results_tab()
st.session_state["listening_download"] = tour.listening("download")
