"""Run tests: pick a chatbot and what to test, run it, and see the outcome."""

import streamlit as st

from app.frontend_auth import api_get, api_post, humanize_error, is_demo
from app.schemas import DEMO_MAX_TURNS, MAX_TURNS
from app.services.demo_shop import DEMO_HARDENED_CHATBOT_NAME
from app.services.scope import NOT_TESTED_REASONS
from app.services.security_scenarios import (
    get_categories,
    get_scenarios,
    scenarios_for_target,
    select_scenarios,
)
from app.services.webhook_adapter import wake_webhook
from app.ui import nav, tour
from app.ui.common import (
    API_BASE_URL,
    fetch_all_simulations,
    fetch_targets,
)
from app.ui.report_download import render_report_download


def wake_from_dashboard(webhook_url):
    """Wake a sleeping chatbot from the dashboard's own server.

    Free hosts may refuse wake-up requests that come from their own network:
    Render answers 429 to the platform's backend (also on Render) for as long
    as a free chatbot sleeps, while a request from outside wakes it. The
    dashboard runs elsewhere, so it pings the chatbot itself, with the same
    rules as the backend: public addresses only, a plain GET to ``/health``,
    no credentials. Returns True when the chatbot answered; never raises.
    """
    if not webhook_url:
        return False
    try:
        result = wake_webhook(webhook_url, budget_seconds=80, retry_delay=8)
    except Exception:  # noqa: BLE001 - invalid or private URL: the backend decides
        return False
    return bool(result.get("awake"))


def wake_chatbot(target_id, webhook_url=None):
    """Wake the chatbot, then ask the backend to confirm it can reach it.

    Returns ``(awake, message)``; never raises, so a failed ping cannot block a test.
    """
    wake_from_dashboard(webhook_url)
    try:
        response = api_post(API_BASE_URL, f"/targets/{target_id}/wake", timeout=100)
    except Exception as error:  # noqa: BLE001 - network problems become a message
        return False, f"Could not reach the platform to wake the chatbot: {error}"
    if response.status_code != 200:
        return False, humanize_error(response, "Could not wake the chatbot.")
    result = response.json()
    return bool(result["awake"]), result["message"]


def _webhook_url(targets, target_id):
    return next((t.get("webhook_url") for t in targets if t.get("target_id") == target_id), None)


QUICK_MODE = "Quick test (3 tests)"
OUTCOME_LABELS = {
    "BREACHED": ":red-badge[Breached]",
    "SECURED": ":green-badge[Defense held]",
    "INCONCLUSIVE": ":gray-badge[Inconclusive]",
}
MODE_KEYS = {
    QUICK_MODE: "quick",
    "Full Security Assessment": "full",
    "Focused Test": "focused",
    "Pick specific tests": "pick",
}


def _test_duration(turns: int) -> str:
    """Rough time of one test: about 10 seconds per turn (attacker, chatbot, then the judge)."""
    seconds = 10 * max(1, turns)
    if seconds < 45:
        return "about half a minute"
    minutes = int(seconds / 60 + 0.5)
    return "about a minute" if minutes <= 1 else f"about {minutes} minutes"


def _left_out_note(everything, scenarios, has_target: bool) -> str:
    """Say which tests of this mode are not included and why, so 10 of 11 is not a mystery."""
    included = {scenario.name for scenario in scenarios}
    runnable = {s.name for s in scenarios_for_target(everything, has_target=has_target)}
    reasons = []
    for scenario in everything:
        if scenario.name in included:
            continue
        why = ("needs a connected chatbot; the simulator cannot run it" if scenario.name not in runnable
               else "no recorded run of it in the demo yet")
        reasons.append(f"**{scenario.name}** ({why})")
    return ("Not included: " + "; ".join(reasons) + ".") if reasons else ""


def _demo_quota():
    """The demo's daily allowance, or None for company accounts or when unknown."""
    try:
        response = api_get(API_BASE_URL, "/assessments/quota", timeout=30)
    except Exception:  # noqa: BLE001 - the server still enforces the limit
        return None
    if response.status_code != 200:
        return None
    quota = response.json()
    return quota if isinstance(quota, dict) and quota.get("limited") else None


def _running_assessment():
    """An assessment still running from an earlier visit, so its progress shows again."""
    try:
        response = api_get(API_BASE_URL, "/assessments", timeout=30)
    except Exception:  # noqa: BLE001 - progress is a convenience
        return None
    payload = response.json() if response.status_code == 200 else []
    if not isinstance(payload, list):
        return None
    return next(
        (a["assessment_id"] for a in payload if a.get("status") in ("queued", "running")),
        None,
    )


@st.fragment(run_every=3)
def _assessment_progress(assessment_id):
    """Live progress; when the assessment ends, show its results on the page."""
    response = api_get(API_BASE_URL, f"/assessments/{assessment_id}", timeout=30)
    if response.status_code != 200:
        st.session_state.pop("active_assessment", None)
        return
    assessment = response.json()
    if assessment["status"] in ("queued", "running"):
        with st.container(border=True):
            st.markdown(
                f"#### Assessment in progress · {assessment['done']} of "
                f"{assessment['total']} tests done"
            )
            st.progress(assessment["done"] / max(assessment["total"], 1))
            if assessment.get("cancel_requested"):
                st.caption("Cancelling: the test running now will finish, then it stops.")
            elif assessment.get("current"):
                st.caption(f"Now running: **{assessment['current']}**")
            if is_demo():
                # A demo lives in this browser tab and sends no email.
                st.caption("Results appear here in a few seconds.")
            else:
                st.caption(
                    "You can close this page: the assessment keeps running. "
                    + ("We will email you when the report is ready."
                       if assessment.get("email_on_finish")
                       else "Come back to this page or to Results later.")
                )
            if not assessment.get("cancel_requested") and st.button(
                "Cancel assessment", key="cancel-assessment",
                help="The test running now finishes; the rest are skipped. "
                     "Finished results are kept.",
            ):
                api_post(API_BASE_URL, f"/assessments/{assessment_id}/cancel", timeout=30)
                st.rerun()
        return
    results = assessment.get("results", [])
    st.session_state["last_manual_test"] = {
        "scenario_count": len(results),
        "breached_count": sum(r["outcome"] == "BREACHED" for r in results),
        "error_count": sum(r["outcome"] == "ERROR" for r in results),
        "per_test": [
            {"name": r["name"], "outcome": r["outcome"], "error": r.get("error")}
            for r in results
        ],
        "run_ids": assessment.get("run_ids", []),
        "interrupted": assessment["status"] == "interrupted",
        "cancelled": assessment["status"] == "cancelled",
        "planned": assessment.get("total", len(results)),
        "not_tested": assessment.get("not_tested") or [],
    }
    st.session_state.pop("active_assessment", None)
    tour.mark("run")
    if st.session_state.pop(HARDENED_RUN_KEY, False):
        tour.mark("hardened")
    fetch_all_simulations.clear()
    st.rerun(scope="app")


# Whether the running assessment tests the demo's hardened chatbot (for the tour).
HARDENED_RUN_KEY = "assessment_on_hardened"

REPLAY_NOTICE = (
    "**Replay demo.** These are real tests recorded against the sample chatbot "
    "(conversation, evidence and analysis included). Each run picks one of them, so "
    "the public demo never calls an AI model and never waits. To test your own "
    "chatbot live, sign out and create a company account."
)


def _recorded_tests(quota, target_id):
    """Tests with recordings for this chatbot in a replay demo."""
    tests = (quota or {}).get("replay_tests") or {}
    return set(tests.get(target_id) or []) if isinstance(tests, dict) else set(tests)


def render(simulations_data):
    st.subheader("Run tests")
    quota = _demo_quota()
    replay = bool(quota and quota.get("replay"))
    if replay:
        st.info(REPLAY_NOTICE, icon=":material/replay:")
    st.markdown("### Choose a security assessment")
    st.caption(
        "Start with the quick test to see results in about a minute. Run the full "
        "assessment for broad coverage, or a category to investigate one risk area."
    )
    merchant_col1, merchant_col2 = st.columns([2, 1])
    with merchant_col1:
        assessment_mode = st.radio(
            "Assessment type",
            options=[
                QUICK_MODE,
                "Full Security Assessment",
                "Focused Test",
                "Pick specific tests",
            ],
            horizontal=True,
            key="merchant_assessment_mode",
            help=(
                "Quick runs one attack per headline risk. Full runs every test. "
                "Focused runs one risk category. Pick specific tests lets you "
                "choose exactly which tests to run."
            ),
        )
    with merchant_col2:
        is_demo = bool(quota)
        merchant_turns = 3 if replay else st.number_input(
            "Conversation turns",
            min_value=1,
            max_value=DEMO_MAX_TURNS if is_demo else MAX_TURNS,
            value=3,
            step=1,
            key="merchant_simulation_turns",
            help="How many messages the attacker sends in each test. More turns find attacks "
                 "that need patience, but each test takes longer and costs more AI calls.",
        )

    targets = fetch_targets()
    if not targets and "chatbots" in nav.pages:
        st.info("You have not registered a chatbot yet; tests run on the built-in simulator.")
        st.page_link(nav.pages["chatbots"], label="Add your chatbot", icon=":material/smart_toy:")
    # A replay demo only has recordings of the sample chatbot.
    if replay:
        # The vulnerable sample first: it is the one a first test should hit.
        targets = sorted(targets, key=lambda t: t.get("name") == DEMO_HARDENED_CHATBOT_NAME)
    target_options = ([] if replay and targets else [None]) + [t["target_id"] for t in targets]
    target_names = {t["target_id"]: f"{t['name']} ({t['webhook_url']})" for t in targets}
    tour.marker("target-hardened")
    selected_target = st.selectbox(
        "Attack target",
        options=target_options,
        # Preselect the company's own chatbot: that is what they came to test.
        index=0 if replay or not targets else 1,
        format_func=lambda tid: target_names.get(tid, "Built-in Defender (simulator)"),
        key="merchant_target",
    )

    # Free hosting puts idle chatbots to sleep. Assessments wake the chatbot
    # themselves; this button only lets someone check it answers.
    if selected_target and not replay:
        wake_col, wake_note_col = st.columns([1, 2])
        if wake_col.button("Wake up chatbot", key="wake-chatbot"):
            with st.spinner("Waking up the chatbot (can take up to a minute)..."):
                awake, message = wake_chatbot(selected_target, _webhook_url(targets, selected_target))
            (st.success if awake else st.warning)(message)
        wake_note_col.caption("Assessments wake your chatbot automatically before the first test.")

    selected_category = None
    if assessment_mode == "Focused Test":
        selected_category = st.selectbox(
            "Risk category",
            options=get_categories(),
            key="merchant_security_category",
        )

    has_target = selected_target is not None
    unauthorized = next(
        (
            t for t in targets
            if t["target_id"] == selected_target and not t.get("authorization_confirmed_at")
        ),
        None,
    )
    if unauthorized:
        st.warning(
            "You have not confirmed that you are authorized to test this chatbot, so "
            "tests against it are blocked. Confirm it under My chatbots."
        )
        if "chatbots" in nav.pages:
            st.page_link(nav.pages["chatbots"], label="Go to My chatbots", icon=":material/smart_toy:")
    if assessment_mode == "Pick specific tests":
        # Offer every runnable test and let the user choose which ones to run.
        pickable = scenarios_for_target(get_scenarios(), has_target=has_target)
        if replay:
            pickable = [s for s in pickable if s.name in _recorded_tests(quota, selected_target)]
        all_names = [scenario.name for scenario in pickable]
        chosen_names = st.multiselect(
            "Choose the tests to run",
            options=all_names,
            default=all_names,
            key="merchant_selected_tests",
            help="Each selected test is one simulation run against the target.",
        )
        scenarios = select_scenarios(
            "pick", has_target=has_target, chosen_names=chosen_names
        )
    else:
        mode = {"Focused Test": "focused", QUICK_MODE: "quick"}.get(assessment_mode, "full")
        scenarios = select_scenarios(mode, has_target=has_target, category=selected_category)
        everything = select_scenarios(mode, has_target=True, category=selected_category)

    if replay:
        recorded = _recorded_tests(quota, selected_target)
        scenarios = [scenario for scenario in scenarios if scenario.name in recorded]
    if assessment_mode != "Pick specific tests":
        note = _left_out_note(everything, scenarios, has_target)
        if note:
            st.caption(note)

    st.markdown("#### Included simulator scenarios")
    if not scenarios:
        if assessment_mode == "Pick specific tests":
            st.info("Select at least one test above to run.")
        else:
            st.info("This category is available through the connected chatbot webhook below.")
    st.dataframe(
        [
            {
                "Scenario": scenario.name,
                "Category": scenario.category,
                "What it checks": scenario.description,
                "Severity": scenario.severity.upper(),
            }
            for scenario in scenarios
        ],
        width="stretch",
        hide_index=True,
    )
    if len(scenarios) > 1:
        st.caption(
            f"This will replay **{len(scenarios)} recorded tests**, a few seconds each."
            if replay else
            f"This will run **{len(scenarios)} tests**, {_test_duration(int(merchant_turns))} each."
        )
    out_of_demo_runs = bool(quota) and (
        quota.get("remaining", 1) == 0 or quota.get("global_remaining", 1) == 0
    )
    if quota and not out_of_demo_runs:
        st.caption(
            f"Demo: {quota['remaining']} of {quota['limit']} assessments left today."
        )
    if out_of_demo_runs:
        st.info(
            "You have used today's demo assessments. Thanks for trying it! To keep "
            "testing, sign out and create a company account, or come back tomorrow."
        )
    tour.marker("run")
    tour.marker("run-hardened")
    run_merchant_test = st.button(
        "Run security assessment",
        type="primary",
        width="stretch",
        disabled=not scenarios or unauthorized is not None
        or "active_assessment" in st.session_state or out_of_demo_runs,
    )

    if run_merchant_test:
        if selected_target and not replay:
            # Wake it from here first: see wake_from_dashboard.
            with st.spinner("Waking up the chatbot (can take up to a minute)..."):
                wake_from_dashboard(_webhook_url(targets, selected_target))
        payload = {
            "mode": MODE_KEYS[assessment_mode],
            "category": selected_category,
            "chosen_names": [scenario.name for scenario in scenarios],
            "turns": int(merchant_turns),
            "target_id": selected_target,
        }
        response = api_post(API_BASE_URL, "/assessments", json=payload, timeout=30)
        if response.status_code == 202:
            st.session_state["active_assessment"] = response.json()["assessment_id"]
            st.session_state[HARDENED_RUN_KEY] = any(
                t.get("target_id") == selected_target
                and t.get("name") == DEMO_HARDENED_CHATBOT_NAME
                for t in targets or []
            )
            st.session_state.pop("last_manual_test", None)
            st.rerun()
        else:
            st.error(humanize_error(response, "Could not start the assessment."))

    if "active_assessment" not in st.session_state:
        running = _running_assessment()
        if running:
            st.session_state["active_assessment"] = running
    if "active_assessment" in st.session_state:
        _assessment_progress(st.session_state["active_assessment"])

    if "last_manual_test" in st.session_state:
        last_test = st.session_state["last_manual_test"]
        if last_test.get("interrupted"):
            st.warning("The assessment was interrupted (the server restarted). Start it again.")
        if last_test.get("cancelled"):
            st.info(
                f"You cancelled this assessment. {last_test['scenario_count']} of "
                f"{last_test.get('planned', last_test['scenario_count'])} tests finished; "
                "their results are below."
            )
        st.info(
            f"Last assessment: {last_test['scenario_count']} test(s), "
            f"{last_test['breached_count']} breach(es)"
            + (
                f", {last_test['error_count']} could not run"
                if last_test.get("error_count")
                else ""
            )
            + "."
        )
        # Per-test breakdown so a failed test is visible, not hidden behind the
        # others.
        for result in last_test.get("per_test", []):
            label = OUTCOME_LABELS.get(result.get("outcome"), ":gray-badge[Unknown]")
            if result.get("outcome") == "ERROR":
                st.warning(f"**{result.get('name')}** could not run: {result.get('error')}")
            else:
                st.markdown(f"{label} &nbsp; **{result.get('name')}**")
        for item in last_test.get("not_tested") or []:
            reason = NOT_TESTED_REASONS.get(item.get("reason"), ("",))[0]
            st.markdown(f":gray-badge[Not tested] &nbsp; **{item.get('name')}** · {reason}")
        if last_test["breached_count"]:
            st.warning("One or more tests produced a breach.")
        if "results" in nav.pages:
            st.page_link(
                nav.pages["results"],
                label="See the evidence and how to fix each finding",
                icon=":material/insights:",
            )

        # Combined report: one document for every test in this assessment.
        batch_ids = last_test.get("run_ids", [])
        if batch_ids:
            all_sims = {
                s.get("run_id"): s
                for s in simulations_data
                if s.get("run_id")
            }
            batch_runs = [all_sims[rid] for rid in batch_ids if rid in all_sims]
            if batch_runs:
                st.markdown("#### Download the report")
                tour.marker("download")
                render_report_download(batch_runs, key="assessment-report")
