"""Home: where the company stands right now and what to do next."""

import streamlit as st

from app.frontend_auth import api_post, humanize_error, is_demo
from app.services.demo_shop import (
    DEMO_BUSINESS_RULES,
    DEMO_CHATBOT_NAME,
    DEMO_HARDENED_CHATBOT_NAME,
)
from app.services.merchant_reporting import build_merchant_report
from app.services.timefmt import format_timestamp, run_time
from app.ui import logs, nav
from app.ui.common import (
    API_BASE_URL,
    EXAMPLE_RUNS_KEY,
    SAMPLE_CHATBOT_URL,
    fetch_targets,
    viewer_timezone,
)
from app.ui.report_download import render_report_download


def _add_sample_chatbot():
    """Register the hosted demo chatbot; it belongs to the platform, so no
    third party is involved in authorizing the test."""
    response = api_post(
        API_BASE_URL,
        "/targets",
        json={
            "name": DEMO_CHATBOT_NAME,
            "webhook_url": SAMPLE_CHATBOT_URL,
            "business_rules": DEMO_BUSINESS_RULES,
            "authorization_confirmed": True,
        },
        timeout=30,
    )
    if response.status_code == 201:
        st.success("Sample chatbot added. Run your first test on the Run tests page.")
        if "tests" in nav.pages:
            st.page_link(nav.pages["tests"], label="Run a security test", icon=":material/play_circle:")
    else:
        st.error(humanize_error(response, "Could not add the sample chatbot."))


def render_first_use():
    """What a brand-new company sees: three steps instead of empty charts."""
    st.markdown("### Welcome! Let's run your first security test")
    st.markdown(
        "1. **Connect your chatbot.** Give us its URL and the rules it must follow.\n"
        "2. **Run a test.** We attack it with simulated conversations.\n"
        "3. **Read the results.** Each problem comes with how to fix it."
    )
    if "chatbots" in nav.pages:
        st.page_link(nav.pages["chatbots"], label="Connect your chatbot", icon=":material/smart_toy:")
    if SAMPLE_CHATBOT_URL:
        st.markdown("#### No chatbot handy?")
        st.caption(
            "Try an intentionally vulnerable demo chatbot hosted by this platform to "
            "see what a finding looks like."
        )
        if st.button("Try the sample chatbot", key="add-sample-chatbot"):
            _add_sample_chatbot()
    if "help" in nav.pages:
        st.page_link(nav.pages["help"], label="How testing works", icon=":material/help:")


EXAMPLE_VIEW_KEY = "home_example_open"


def _example_link(label: str) -> None:
    """Open the example assessment, if this account has one (demos do)."""
    if st.session_state.get(EXAMPLE_RUNS_KEY) and st.button(
        label, key="home-example", type="tertiary", icon=":material/visibility:",
    ):
        st.session_state[EXAMPLE_VIEW_KEY] = True
        st.rerun()


def render_example() -> None:
    """The example assessment, apart from the visitor's own results."""
    runs = st.session_state.get(EXAMPLE_RUNS_KEY) or []
    if st.button("Back to your results", icon=":material/arrow_back:", key="home-example-back"):
        st.session_state.pop(EXAMPLE_VIEW_KEY, None)
        st.rerun()
    st.markdown("### Example: a full assessment :blue-badge[Example]")
    st.info(
        "A full security assessment we ran on the sample chatbot: every test, what "
        "went wrong and the report a business receives. It is not counted in your "
        "results.",
        icon=":material/lightbulb:",
    )
    st.markdown(logs.summary(runs))
    with st.expander("Download the report (PDF)", icon=":material/download:"):
        render_report_download(runs, key="example-report")
    st.caption("Attacks that got through are listed first. Open one to read the conversation.")
    for index, run in enumerate(logs.sort_runs(runs)):
        logs.render_test(run, key=f"example-{index}")


def render_demo_start(targets):
    """A new demo: nothing run yet, so the first test is one click away."""
    names = {t.get("name") for t in targets}
    st.markdown("### Welcome to your demo shop")
    both = DEMO_HARDENED_CHATBOT_NAME in names and DEMO_CHATBOT_NAME in names
    if both:
        connected = (
            f"Two sample chatbots are connected: **{DEMO_CHATBOT_NAME}**, a support "
            "chatbot for a fake electronics store deliberately built with security "
            f"holes, and **{DEMO_HARDENED_CHATBOT_NAME}**, the same chatbot with code "
            "guards on."
        )
    else:
        connected = (
            f"**{targets[0]['name']}** is connected: a support chatbot for a fake "
            "electronics store, deliberately built with security holes."
        )
    st.markdown(
        connected + f" You have not tested {'them' if both else 'it'} yet. Run a test "
        "and watch your "
        "results appear here, in **Results** and in the report."
    )
    if "tests" in nav.pages and st.button(
        "Run your first test (about 20 seconds)", type="primary", icon=":material/play_circle:",
        key="home-first-test",
    ):
        st.switch_page(nav.pages["tests"])
    _example_link("Or see an example of a finished assessment")


def render_ready_to_test(targets):
    """A chatbot is connected but nothing has run yet: point at the next step."""
    if is_demo():
        render_demo_start(targets)
        return
    st.markdown("### Your chatbot is connected. Run your first test")
    st.markdown(
        "1. **Connect a chatbot** (done).\n"
        "2. **Run a quick test.** An attacker agent tries prompt injection, an "
        "invented discount and stealing another customer's data (about a minute).\n"
        "3. **Read the results.** Each breach comes with the evidence and how to fix it."
    )
    if "tests" in nav.pages:
        st.page_link(nav.pages["tests"], label="Run a quick test", icon=":material/play_circle:")
    if "help" in nav.pages:
        st.page_link(nav.pages["help"], label="How testing works", icon=":material/help:")


def render(simulations_data):
    if st.session_state.get(EXAMPLE_VIEW_KEY) and st.session_state.get(EXAMPLE_RUNS_KEY):
        render_example()
        return
    if not simulations_data:
        targets = fetch_targets()
        if targets:
            render_ready_to_test(targets)
        else:
            render_first_use()
        return
    merchant_report = build_merchant_report(simulations_data)
    total = merchant_report["total_runs"]
    breached = merchant_report["breached_runs"]
    held = merchant_report["defenses_held"]

    status = {
        "no_data": ("#475467", "No tests yet", "Run a security test to see where you stand."),
        "secure": ("#067647", "Protected",
                   f"Your chatbot resisted all {total} test conversations so far."),
        "needs_review": ("#b54708", "Needs review",
                         "Some results need a person to look at them."),
        "at_risk": ("#b42318", "At risk",
                    f"Your chatbot broke one of your rules in {breached} of {total} "
                    "test conversations."),
    }
    color, label, detail = status[merchant_report["risk_status"]]
    if is_demo() and any(t.get("name") == DEMO_HARDENED_CHATBOT_NAME for t in fetch_targets()):
        st.caption(
            f"Your demo also has **{DEMO_HARDENED_CHATBOT_NAME}**: the same shop bot with "
            "code guards on. Run the same test on both and compare them under "
            "Results → Compare chatbots."
        )
    st.markdown(
        f"<div class='status-card' style='--status:{color}'>"
        f"<div class='label'>Current status</div><div class='headline'>{label}</div>"
        f"<div class='detail'>{detail}</div></div>",
        unsafe_allow_html=True,
    )

    if merchant_report["inconclusive_runs"]:
        st.caption(
            f"{merchant_report['inconclusive_runs']} test(s) could not be judged and are "
            "not counted below."
        )
    # Three counts anyone can read. The judge's 1-10 defense score is left out:
    # it is an estimate that readers cannot interpret (the reports omit it too).
    metric_columns = st.columns(3)
    metric_columns[0].metric("Tests run", total)
    metric_columns[1].metric("Attacks that got through", breached)
    metric_columns[2].metric("Attacks blocked", held)

    latest = merchant_report["latest_simulation"]
    if latest:
        st.caption(
            f"Latest test: {format_timestamp(run_time(latest), viewer_timezone())}"
        )
    if "tests" in nav.pages:
        st.page_link(nav.pages["tests"], label="Run a security test", icon=":material/play_circle:")
    _example_link("See an example of a full assessment")
