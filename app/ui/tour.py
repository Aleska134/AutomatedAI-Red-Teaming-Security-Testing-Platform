"""A step-by-step guide through the demo, offered every time a demo starts.

The guide is a small panel pinned to the corner of the screen, so the current
instruction stays in view while the visitor scrolls to do it. Next to each
control the step needs, a marker says "this one". Steps that ask for an action
(run a test, download the report, open an assessment) move on by themselves
when the visitor does it, so finishing the tour means having done each thing
once. Built from ordinary Streamlit elements, not floating tooltips, which lose
their place every time Streamlit redraws. The sidebar's "Show the tour" starts
it again.
"""

import streamlit as st

from app.frontend_auth import TOUR_DONE_KEY as DONE_KEY  # actions: run, download, open, hardened
from app.frontend_auth import TOUR_MIN_KEY as MIN_KEY  # the panel folded into a button
from app.frontend_auth import TOUR_STATE_KEY, is_demo, logout
from app.ui import nav

TOAST_KEY = "demo_tour_toast"

PAGE_TITLES = {"home": "Home", "tests": "Run tests", "results": "Results"}
TOTAL = 5  # numbered steps, between the welcome and the end
CHECKLIST = {
    1: "See the overview",
    2: "Run a test",
    3: "Download the report",
    4: "Read the evidence",
    5: "Compare with the hardened chatbot",
}

# step -> (title, text). Step 5 has a second text once the hardened chatbot
# has been tested.
STEPS = {
    0: ("Want a 2-minute tour?",
        "You will attack a sample support chatbot, read the evidence and download the "
        "report the platform writes for the business. Everything here is a sandbox. "
        "This panel stays here while you scroll, and each step moves on by itself "
        "when you do it."),
    1: ("Your overview",
        "**Home** shows where your chatbot stands: the overall status and how many "
        "attacks got through. It is empty for now: your results appear here as you "
        "test. Next, run a test."),
    2: ("Run a test",
        "Keep **Quick test** and **Sample chatbot (intentionally vulnerable)**, then "
        "press **Run security assessment**. Recorded attacks replay in a few seconds."),
    3: ("Download the report",
        "Below the results, pick a language and download a report. The **summary** "
        "(2 pages) is for managers; the **full report** has every conversation and "
        "the technical details."),
    4: ("Read the evidence",
        "In **Results › History**, press **Open** on the latest assessment to read each "
        "conversation, with the chatbot's exact words highlighted. **Findings** lists "
        "every problem and how to fix it."),
    5: ("Compare with the hardened chatbot",
        "Same attacks, stronger defenses. On **Run tests**, choose **Sample chatbot "
        "(hardened)** under **Attack target** and run the quick test again."),
    6: ("You know the whole loop",
        "- **Run tests**: pick a chatbot and how much to test.\n"
        "- **Results › Findings**: what failed and how to fix it.\n"
        "- **Results › History**: every conversation, word for word, and its reports.\n"
        "- **Results › Compare chatbots**: before and after a fix.\n\n"
        "To test your own chatbot, create a company account and add it in "
        "**My chatbots**. **Help** explains every page."),
}
STEP_5_DONE = (
    "Done. **Results › Compare chatbots** shows both chatbots side by side: which "
    "attacks each one stopped. Have a look, then finish the tour."
)

# The action that completes a step, and what to say when it happens.
ACTIONS = {
    2: ("run", "Test finished. Next: download the report below."),
    3: ("download", "Report downloaded. Next: read the evidence in Results."),
    4: ("open", "That is the evidence. Next: test the hardened chatbot."),
}
HARDENED_TOAST = "Hardened chatbot tested. Next: compare them in Results."

# Markers: the step and the control they sit next to.
MARKERS = {
    "run": "Tour: press this button.",
    "target-hardened": "Tour: choose Sample chatbot (hardened) here.",
    "run-hardened": "Tour: then press this button.",
    "download": "Tour: download either version.",
    "history": "Tour: open the History tab and press Open on the latest assessment.",
    "compare": "Tour: the comparison is in the Compare chatbots tab.",
}


def current_step():
    step = st.session_state.get(TOUR_STATE_KEY)
    return step if isinstance(step, int) and step in STEPS else None


def _active():
    return current_step() is not None and is_demo()


def _done() -> set:
    done = st.session_state.get(DONE_KEY)
    return done if isinstance(done, set) else set()


def mark(action: str) -> None:
    """Record something the visitor did, for the step waiting on it."""
    if not _active():
        return
    st.session_state[DONE_KEY] = _done() | {action}
    if action == "hardened" and current_step() == 5:
        st.session_state[TOAST_KEY] = HARDENED_TOAST


def listening(action: str) -> bool:
    """Whether the tour waits for this action (so the control reports it)."""
    step = current_step()
    return _active() and step in ACTIONS and ACTIONS[step][0] == action


def on_download() -> None:
    mark("download")


def marker(name: str) -> None:
    """A "this one" label next to the control the current step needs."""
    if not _active():
        return
    step, done = current_step(), _done()
    wanted = {
        2: {"run"},
        3: {"download"},
        4: {"history"},
        5: {"compare"} if "hardened" in done else {"target-hardened", "run-hardened"},
    }.get(step, set())
    if name not in wanted:
        return
    st.markdown(
        f'<div class="tour-marker" role="note">&darr;&nbsp; {MARKERS[name]}</div>',
        unsafe_allow_html=True,
    )


def results_tab():
    """The Results tab to open first while the tour points at one."""
    step = current_step()
    if not _active() or step not in (4, 5, 6):
        return None
    if step == 4 or (step == 5 and "hardened" not in _done()):
        return "History"
    return "Compare chatbots"


def _page_of(step: int):
    if step == 5:
        return "results" if "hardened" in _done() else "tests"
    return {1: "home", 2: "tests", 3: "tests", 4: "results"}.get(step)


def _set(step) -> None:
    if step is None:
        for key in (TOUR_STATE_KEY, DONE_KEY, MIN_KEY):
            st.session_state.pop(key, None)
    else:
        st.session_state[TOUR_STATE_KEY] = step


def _go(step, here: str) -> None:
    """Move to a step and, if it belongs on another page, to that page."""
    _set(step)
    page = _page_of(step) if step is not None else None
    if page and page != here and page in nav.pages:
        st.switch_page(nav.pages[page])
    st.rerun()


def _row():
    """Buttons side by side on the left, not spread over the whole width."""
    return st.container(horizontal=True, vertical_alignment="center", gap="small")


def _advance() -> int:
    """Move past every step whose action is already done, with a toast for each."""
    step, done = current_step(), _done()
    while step in ACTIONS and ACTIONS[step][0] in done:
        st.session_state[TOAST_KEY] = ACTIONS[step][1]
        step += 1
    _set(step)
    return step


def _checklist(step: int, key: str) -> None:
    lines = []
    for number, label in CHECKLIST.items():
        if number < step:
            lines.append(f":green[:material/check_circle:] ~~{label}~~")
        elif number == step:
            lines.append(f":primary[:material/radio_button_checked:] **{label}**")
        else:
            lines.append(f":gray[:material/radio_button_unchecked: {label}]")
    with st.container(key=key):
        st.markdown("  \n".join(lines))


def _folded(step: int) -> None:
    with st.container(key="tour-mini"):
        label = "Tour" if step in (0, 6) else f"Tour · step {step} of {TOTAL}"
        if st.button(label, key="m-tour-unfold", icon=":material/tour:", type="primary"):
            st.session_state.pop(MIN_KEY, None)
            st.rerun()


def render(here: str, sidebar=None) -> None:
    """The tour, if the demo's tour is on: in the sidebar on a computer (it never
    covers the page there), as a bar at the bottom on a phone, where the sidebar
    is closed. Both are drawn; the stylesheet shows the one that fits the screen.
    ``sidebar`` is a container reserved under the menu, above the profile."""
    if not _active():
        return
    if current_step() == 1 and here == "tests":
        # Went straight to Run tests (Home's "Run your first test"): that is step 2.
        _set(2)
    step = _advance()
    done = _done()
    if here == "results" and step == 5 and "hardened" in done and "compare-view" not in done:
        # Arriving at Results, show the comparison straight away (once, so the
        # visitor can still change the view). Set here, before the page draws
        # the radio: a value set from another page is dropped with the widget.
        st.session_state["analytics_view"] = "Compare two chatbots"
        st.session_state[DONE_KEY] = done | {"compare-view"}
    toast = st.session_state.pop(TOAST_KEY, None)
    if toast:
        st.toast(f"Tour: {toast}", icon=":material/check_circle:")

    with (sidebar if sidebar is not None else st.sidebar.container()):
        _panel(step, here, key="tour-side", prefix="")
    if st.session_state.get(MIN_KEY):
        _folded(step)
    else:
        _panel(step, here, key="tour-card", prefix="m-")


def _panel(step: int, here: str, key: str, prefix: str) -> None:
    """One copy of the tour panel. The phone's copy (``prefix`` "m-") can fold."""
    title, text = STEPS[step]
    if step == 5 and "hardened" in _done():
        text = STEP_5_DONE
    with st.container(border=True, key=key):
        head = st.container(horizontal=True, vertical_alignment="center")
        head.caption("Tour" if step in (0, 6) else f"Tour · step {step} of {TOTAL}")
        if prefix and head.button("", key=f"{prefix}tour-fold",
                                  icon=":material/close_fullscreen:", type="tertiary",
                                  help="Make the tour small"):
            st.session_state[MIN_KEY] = True
            st.rerun()
        st.markdown(f"**{title}**")
        st.markdown(text)
        if 1 <= step <= TOTAL:
            _checklist(step, key=f"{prefix}tour-checklist")

        row = _row()
        page = _page_of(step)
        if page and page != here:
            name = PAGE_TITLES.get(page, page)
            if row.button(f"Go to {name}", key=f"{prefix}tour-goto-{step}", type="primary",
                          icon=":material/arrow_forward:"):
                _go(step, here)
        elif step == 0:
            if row.button("Start the tour", key=f"{prefix}tour-start", type="primary"):
                _go(1, here)
        elif step == 6:
            if row.button("Create a company account", key=f"{prefix}tour-signup",
                          type="primary"):
                logout()
                st.query_params["start"] = "signup"
                st.rerun()
            if row.button("Keep exploring", key=f"{prefix}tour-explore"):
                _go(None, here)
            return
        elif step == 1:
            if row.button("Next", key=f"{prefix}tour-next-1", type="primary",
                          icon=":material/arrow_forward:"):
                _go(2, here)
        elif step == 5 and "hardened" in _done():
            if row.button("Finish the tour", key=f"{prefix}tour-finish", type="primary"):
                _go(6, here)

        if step in ACTIONS or (step == 5 and "hardened" not in _done()):
            if row.button("Skip step", key=f"{prefix}tour-next-{step}", type="tertiary"):
                _go(6 if step == 5 else step + 1, here)
        if step > 1 and row.button("Back", key=f"{prefix}tour-back-{step}", type="tertiary"):
            # Going back to an action step means doing it again.
            st.session_state[DONE_KEY] = _done() - {ACTIONS.get(step - 1, ("",))[0]}
            _go(step - 1, here)
        if row.button("Skip the tour", key=f"{prefix}tour-skip-{step}", type="tertiary"):
            _go(None, "")
