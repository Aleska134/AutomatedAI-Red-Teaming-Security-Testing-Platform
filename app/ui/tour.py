"""A step-by-step guide through the demo, offered every time a demo starts.

Built from ordinary Streamlit elements (a card at the top of the page) rather
than floating tooltips, which lose their place every time Streamlit redraws.
Every card can be skipped; the sidebar's "Show the tour" starts it again.
"""

import streamlit as st

from app.frontend_auth import TOUR_STATE_KEY, is_demo, logout
from app.ui import nav

PAGE_TITLES = {"home": "Home", "tests": "Run tests", "results": "Results"}
TOTAL = 5  # numbered steps, between the welcome and the end

# step -> (page it belongs to, title, text). "any" shows on every page; a
# tuple shows the full card on each of those pages (the first is where "Go to"
# leads).
STEPS = {
    0: ("home", "Want a 2-minute tour?",
        "You will attack a sample support chatbot, read the evidence and download the "
        "report the platform writes for the business. Everything here is a sandbox."),
    1: ("home", "This is your starting point",
        "This page already shows a full example assessment of the sample chatbot: how "
        "many attacks got through and the overall risk. Next, run a test yourself."),
    2: ("tests", "Run a test",
        "Keep **Quick test** and **Sample chatbot (intentionally vulnerable)**, then press "
        "**Run security assessment**. It replays real recorded attacks in a few seconds."),
    3: ("tests", "Download the report",
        "Scroll down to **Download the report**. The executive summary (2 pages) is for "
        "managers; the full report has every conversation and the technical details."),
    4: ("results", "See the evidence",
        "**Findings** lists every problem with how to fix it. In **History**, press "
        "**Open** on the latest assessment to read each conversation with the chatbot's "
        "exact words highlighted."),
    5: (("results", "tests"), "Compare with the hardened chatbot",
        "Run the same quick test on **Sample chatbot (hardened)**, then open "
        "**Compare chatbots** here: same attacks, different defenses."),
    6: ("any", "That's the tour",
        "This is what testing your own chatbot looks like: connect it, run the attacks, "
        "and hand the report to your team."),
}


def current_step():
    step = st.session_state.get(TOUR_STATE_KEY)
    return step if isinstance(step, int) and step in STEPS else None


def _set(step) -> None:
    if step is None:
        st.session_state.pop(TOUR_STATE_KEY, None)
    else:
        st.session_state[TOUR_STATE_KEY] = step


def _pages(page) -> tuple:
    return page if isinstance(page, tuple) else (page,)


def _go(step, here: str) -> None:
    """Move to a step and, if it is shown elsewhere, to its page."""
    _set(step)
    pages = _pages(STEPS[step][0]) if step is not None else (here,)
    if "any" not in pages and here not in pages and pages[0] in nav.pages:
        st.switch_page(nav.pages[pages[0]])
    st.rerun()


def _row():
    """Buttons side by side on the left, not spread over the whole width."""
    return st.container(horizontal=True, vertical_alignment="center", gap="small")


def _skip_button(row, step: int) -> None:
    if row.button("Skip the tour", key=f"tour-skip-{step}", type="tertiary"):
        _go(None, "")


def _test_finished() -> bool:
    return "last_manual_test" in st.session_state


def render(here: str) -> None:
    """The tour card for this page, if the demo's tour is on."""
    step = current_step()
    if step is None or not is_demo():
        return
    if step == 2 and here == "tests" and _test_finished():
        # The page is scrolled down to the results by now, far from this card:
        # move on by itself and say so where the reader is looking.
        step = 3
        _set(step)
        st.toast("Tour: test finished. Next, download the report below.", icon=":material/tour:")
    page, title, text = STEPS[step]
    with st.container(border=True, key="tour-card"):
        if "any" not in _pages(page) and here not in _pages(page):
            page = _pages(page)[0]
            st.markdown(f"**Tour · step {step} of {TOTAL}:** {title}. It continues on "
                        f"**{PAGE_TITLES.get(page, page)}**.")
            row = _row()
            if row.button(f"Go to {PAGE_TITLES.get(page, page)}", key=f"tour-goto-{step}",
                         type="primary"):
                _go(step, here)
            _skip_button(row, step)
            return

        label = "Tour" if step in (0, 6) else f"Tour · step {step} of {TOTAL}"
        st.caption(label)
        st.markdown(f"#### {title}")
        st.markdown(text)

        if step == 0:
            row = _row()
            if row.button("Start the tour", key="tour-start", type="primary"):
                _go(1, here)
            _skip_button(row, step)
        elif step == 6:
            row = _row()
            if row.button("Create a company account", key="tour-signup", type="primary"):
                logout()
                st.query_params["start"] = "signup"
                st.rerun()
            if row.button("Keep exploring", key="tour-explore"):
                _go(None, here)
        else:
            row = _row()
            if step == 2:
                row.caption("The next step starts by itself when the test finishes.")
            elif row.button("Next", key=f"tour-next-{step}", type="primary",
                            icon=":material/arrow_forward:"):
                _go(step + 1, here)
            if step > 1 and row.button("Back", key=f"tour-back-{step}", type="tertiary"):
                _go(step - 1, here)
            _skip_button(row, step)
