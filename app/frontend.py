import sys
from pathlib import Path

import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.branding import PRODUCT_NAME  # noqa: E402
from app.frontend_auth import (  # noqa: E402 - needs sys.path tweak above
    current_company,
    current_role,
    is_authenticated,
    render_admin_panel,
    render_auth_gate,
    render_sidebar_profile,
)
from app.ui import feedback, guide, home, my_chatbots, nav, results, run_tests, tour  # noqa: E402
from app.ui.common import (  # noqa: E402
    API_BASE_URL,
    EXAMPLE_RUNS_KEY,
    fetch_all_simulations,
    split_examples,
)
from app.ui.theme import apply_theme, brand_bar  # noqa: E402

# Configure the core Streamlit page parameters
st.set_page_config(
    page_title=PRODUCT_NAME,
    page_icon=":material/shield:",
    layout="wide"
)
apply_theme()

# Authentication gate: unauthenticated users see sign in / create account /
# forgot password, and the rest of the dashboard does not render.
# It runs through a hidden menu: after signing out (or leaving the demo) the
# browser otherwise keeps showing the dashboard menu of the last run. Every
# dashboard address shows it, so a link to /chatbots is not "page not found".
SIGNED_OUT_PATHS = ("home", "tests", "results", "chatbots", "help", "feedback", "admin")


def _gate_page(path):
    def run():
        render_auth_gate(API_BASE_URL)

    return st.Page(run, title=PRODUCT_NAME, url_path=path, default=path == "home")


if not is_authenticated():
    st.navigation([_gate_page(path) for path in SIGNED_OUT_PATHS], position="hidden").run()
    st.stop()

# The demo tour sits in the sidebar under the menu, above the profile; the page
# fills this slot when it runs.
tour_slot = st.sidebar.container()
render_sidebar_profile(API_BASE_URL)

brand_bar()

# A company awaiting approval can sign in but cannot run anything yet; say so
# instead of letting every action fail.
if current_role() != "admin" and current_company().get("status") != "active":
    st.info(
        "Your company account is waiting for an administrator to approve it. "
        "Until then you cannot connect chatbots or run tests. Want to look around "
        "now? Sign out and choose **Try the demo**."
    )
    st.stop()

# The demo's example assessment stays out of every page's figures; Home shows
# it on request.
simulations_data, _examples = split_examples(
    fetch_all_simulations(st.session_state.get("access_token", ""))
)
st.session_state[EXAMPLE_RUNS_KEY] = _examples


def _page(module, key):
    """Wrap a page module's ``render`` as the zero-argument callable Streamlit wants,
    with the demo tour's card (if it is on) at the top."""

    def run():
        tour.render(key, sidebar=tour_slot)
        module.render(simulations_data)

    return run


def _admin_page():
    render_admin_panel(API_BASE_URL)


# -------------------------------------------------------------------
# PAGES (the admin page is only registered for admins)
# -------------------------------------------------------------------
nav.pages.clear()
nav.pages.update(
    home=st.Page(_page(home, "home"), title="Home", icon=":material/home:", url_path="home", default=True),
    tests=st.Page(_page(run_tests, "tests"), title="Run tests", icon=":material/play_circle:", url_path="tests"),
    results=st.Page(_page(results, "results"), title="Results", icon=":material/insights:", url_path="results"),
    chatbots=st.Page(_page(my_chatbots, "chatbots"), title="My chatbots", icon=":material/smart_toy:", url_path="chatbots"),
    help=st.Page(_page(guide, "help"), title="Help", icon=":material/help:", url_path="help"),
    feedback=st.Page(_page(feedback, "feedback"), title="Feedback", icon=":material/rate_review:", url_path="feedback"),
)
if current_role() == "admin":
    nav.pages["admin"] = st.Page(_admin_page, title="Admin", icon=":material/admin_panel_settings:", url_path="admin")

st.navigation(list(nav.pages.values())).run()
