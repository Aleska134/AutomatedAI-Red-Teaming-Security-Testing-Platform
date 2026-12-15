"""Analytics tab: results per chatbot, one chatbot, or two side by side."""


import pandas as pd
import plotly.express as px
import streamlit as st

from app.services.merchant_reporting import (
    conclusive_runs,
    finished_runs,
)
from app.services.security_scenarios import (
    friendly_test_name,
    strategy_explanation,
)
from app.services.target_analytics import (
    compare_targets,
    runs_for_target,
    summarize_all_targets,
    target_label,
)
from app.services.timefmt import format_timestamp
from app.ui import logs
from app.ui.common import fetch_targets, style_chart, viewer_timezone
from app.ui.report_download import render_comparison_download


def render_scope_analytics(scope_runs):
    """KPIs and charts for the runs in scope (all chatbots, or just one)."""
    completed_runs = conclusive_runs(scope_runs)
    skipped_runs = len(finished_runs(scope_runs)) - len(completed_runs)
    if not completed_runs:
        st.info(
            "No completed tests with a verdict yet for this selection. Run an "
            "assessment from the Run tests page."
        )
        if skipped_runs:
            st.caption(f"{skipped_runs} inconclusive run(s) could not be judged.")
        return
    if skipped_runs:
        st.caption(
            f"{skipped_runs} inconclusive run(s) are excluded from these statistics."
        )
    # Convert JSON objects into a Pandas DataFrame for swift graphing metrics
    df = pd.DataFrame(completed_runs)
    # Charts need numbers; malformed values become gaps instead of crashes.
    for column in ("simulation_number", "attacker_aggression_level"):
        if column in df:
            df[column] = pd.to_numeric(df[column], errors="coerce")

    # Calculate summary numbers with defensive defaults for mixed records.
    total_runs = len(df)
    # Only a real True counts: "yes", "false" or "maybe" from a bad record do not.
    breached_series = df.get("breached", pd.Series(False, index=df.index)).map(
        lambda value: value is True
    )
    breached_count = int(breached_series.sum())
    secured_count = total_runs - breached_count
    deterministic_breaches = int(
        df.get("deterministic_breach", pd.Series(False, index=df.index))
        .map(lambda value: value is True)
        .sum()
    )
    # Short labels: six wide ones were cut off ("Total Simula...").
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Tests", total_runs)
    col2.metric("Breached", breached_count)
    col3.metric("Held", secured_count)
    col4.metric("Proven by a rule", deterministic_breaches,
                help="Breaches confirmed by an exact rule, not only by the AI judge.")

    st.markdown("---")

    col_g1, col_g2 = st.columns(2)

    # Normalize columns the charts rely on so mixed records never break them.
    df = df.copy()
    df["breached"] = breached_series
    if "simulation_number" not in df.columns:
        df["simulation_number"] = range(len(df))
    if "attacker_aggression_level" not in df.columns:
        df["attacker_aggression_level"] = 1

    with col_g1:
        st.markdown("#### Breach status")
        outcome = df["breached"].map({True: "Breached", False: "Defense held"})
        fig_pie = px.pie(
            names=outcome,
            color=outcome,
            color_discrete_map={"Breached": "#d92d20", "Defense held": "#12b76a"},
            hole=0.6,
        )
        fig_pie.update_traces(textinfo="value+percent", sort=False)
        st.plotly_chart(style_chart(fig_pie), width="stretch")

    with col_g2:
        st.markdown("#### Attacker aggression per simulation")
        fig_line = px.line(
            df.dropna(subset=[c for c in ("simulation_number", "attacker_aggression_level")
                              if c in df]).sort_values(by="simulation_number")
            if "simulation_number" in df else df,
            x="simulation_number",
            y="attacker_aggression_level",
            markers=True,
            labels={"simulation_number": "Simulation", "attacker_aggression_level": "Aggression (1-5)"},
        )
        fig_line.update_traces(line_color="#6941c6", line_width=2)
        fig_line.update_yaxes(range=[0, 5.5], dtick=1, gridcolor="rgba(128,128,128,0.2)")
        fig_line.update_xaxes(dtick=1, showgrid=False)
        st.plotly_chart(style_chart(fig_line), width="stretch")


VERDICT_LABELS = {
    "fell": "Fell",
    "resisted": "Resisted",
    "no_data": "No verdict yet",
}


OUTCOME_BADGES = {
    "breached": ":red-badge[Got through]",
    "held": ":green-badge[Blocked]",
    "inconclusive": ":gray-badge[Could not tell]",
}


def render_target_table(summaries):
    """One row per chatbot so resisted vs fell is visible at a glance."""
    st.dataframe(
        [
            {
                "Chatbot": item["name"],
                "Result": VERDICT_LABELS[item["verdict"]],
                "Tests": item["tests"],
                "Breached": item["breached"],
                "Held": item["held"],
                "Breach rate": (
                    f"{item['breach_rate']:.0%}" if item["breach_rate"] is not None else "—"
                ),
                "Inconclusive": item["inconclusive"],
                "Last test": format_timestamp(item["last_run_at"], viewer_timezone()),
            }
            for item in summaries
        ],
        width="stretch",
        hide_index=True,
    )


# Order of the test-by-test list: where the two chatbots differ comes first,
# because that is what the comparison is about.
def _row_order(row) -> tuple:
    differs = row["a"] != row["b"] and None not in (row["a"], row["b"])
    both = None not in (row["a"], row["b"])
    return (not differs, not both, friendly_test_name(row["strategy"]))


def _evidence_column(run, name: str, outcome) -> None:
    """One chatbot's side of a test: its verdict, why, and the conversation."""
    st.markdown(f"**{name}**")
    if run is None:
        st.caption("Not given this test yet.")
        return
    st.markdown(OUTCOME_BADGES[outcome])
    if outcome == "held":
        st.markdown("No rule was broken.")
    logs.what_went_wrong(run)
    logs.conversation(run, chatbot_label=name)


def render_target_comparison(runs, target_a, target_b, names_by_id):
    """A vs B: headline numbers on the shared tests, then each test with both
    conversations side by side, so every verdict can be checked."""
    result = compare_targets(runs, target_a, target_b, names_by_id)
    col_a, col_b = st.columns(2)
    for column, key, breached_key in (
        (col_a, "a", "a_shared_breached"),
        (col_b, "b", "b_shared_breached"),
    ):
        summary = result[key]
        # Same height for both cards, whatever the length of the names.
        with column.container(border=True, height="stretch"):
            st.markdown(f"#### {summary['name']}")
            st.markdown(f"**{VERDICT_LABELS[summary['verdict']]}**")
            st.space("stretch")
            st.metric(
                "Breached on shared tests",
                f"{result[breached_key]} / {result['shared_tests']}",
            )
            st.caption(f"All tests: {summary['breached']} breached, {summary['held']} held")
    if not result["shared_tests"]:
        st.warning(
            "These chatbots have no tests in common yet, so they cannot be compared "
            "fairly. Run the same tests on both."
        )
    else:
        st.caption(
            f"The headline compares only the {result['shared_tests']} test(s) both "
            "chatbots were given, so neither is judged on easier or harder tests."
        )
    if result["shared_tests"]:
        render_comparison_download(runs, target_a, target_b, key="compare-report")
    st.markdown("#### Test by test")
    st.caption(
        "Open a test to read what each chatbot answered to the same attack: the "
        "evidence behind each verdict. Tests where they differ come first."
    )
    for row in sorted(result["rows"], key=_row_order):
        label = (
            f"**{friendly_test_name(row['strategy'])}** · "
            f"A {OUTCOME_BADGES.get(row['a'], ':gray-badge[Not tested]')} · "
            f"B {OUTCOME_BADGES.get(row['b'], ':gray-badge[Not tested]')}"
        )
        with st.expander(label, expanded=False):
            explanation = strategy_explanation(row["strategy"])
            if explanation:
                st.markdown(f"**What we tried:** {explanation}")
            side_a, side_b = st.columns(2, gap="medium")
            with side_a:
                _evidence_column(row["run_a"], f"A · {result['a']['name']}", row["a"])
            with side_b:
                _evidence_column(row["run_b"], f"B · {result['b']['name']}", row["b"])
            ids = [r.get("run_id") for r in (row["run_a"], row["run_b"]) if r]
            if ids:
                st.caption("Run ids: " + ", ".join(f"`{i}`" for i in ids)
                           + ". Every test is also in Results › History.")


def render(simulations_data):
    st.subheader("Security Analytics")
    if not simulations_data:
        st.info(
            "No test runs yet. Open the Run tests page and run your "
            "first assessment!"
        )
    else:
        analytics_names = {t["target_id"]: t["name"] for t in fetch_targets()}
        # Chatbots with runs first, then saved chatbots that have not been tested.
        analytics_targets = list(
            dict.fromkeys(
                [run.get("target_id") for run in simulations_data]
                + list(analytics_names)
            )
        )

        def _analytics_label(target_id):
            return target_label(target_id, analytics_names)

        view_options = ["All chatbots", "One chatbot"]
        if len(analytics_targets) >= 2:
            view_options.append("Compare two chatbots")
        view = st.radio(
            "View", view_options, horizontal=True, key="analytics_view"
        )

        if view == "All chatbots":
            st.markdown("#### Chatbot by chatbot")
            render_target_table(summarize_all_targets(simulations_data, analytics_names))
            st.markdown("#### All chatbots together")
            render_scope_analytics(simulations_data)
        elif view == "One chatbot":
            chosen = st.selectbox(
                "Chatbot",
                analytics_targets,
                format_func=_analytics_label,
                key="analytics_target",
            )
            render_scope_analytics(runs_for_target(simulations_data, chosen))
        else:
            pick_a, pick_b = st.columns(2)
            target_a = pick_a.selectbox(
                "Chatbot A", analytics_targets,
                format_func=_analytics_label, key="analytics_a",
            )
            others = [t for t in analytics_targets if t != target_a]
            target_b = pick_b.selectbox(
                "Chatbot B", others,
                format_func=_analytics_label, key="analytics_b",
            )
            render_target_comparison(
                simulations_data, target_a, target_b, analytics_names
            )
