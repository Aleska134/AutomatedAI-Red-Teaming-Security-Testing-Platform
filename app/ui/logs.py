"""History: every assessment as one readable entry, then each test in plain words.

A list first ("Support bot · 28 Nov · 3 of 11 attacks got through"); opening an
entry shows each test with what was tried, what went wrong and the
conversation. Scores, rule ids and tool calls stay behind a "technical
details" switch for engineers.
"""

from collections import defaultdict

import streamlit as st

from app.frontend_auth import api_get
from app.services.batch_runner import target_display_name
from app.services.design_risks import design_risks
from app.services.owasp import owasp_label
from app.services.run_report import RULE_TITLES
from app.services.safe_data import as_int, as_records
from app.services.scope import scope_rows
from app.services.security_scenarios import run_test_name, strategy_explanation
from app.services.timefmt import format_duration, format_timestamp, run_time
from app.ui import tour
from app.ui.common import API_BASE_URL, fetch_target_names, viewer_timezone
from app.ui.report_download import render_report_download
from app.ui.safe_text import conversation_html, masked_markdown

OPEN_KEY = "history_open"


def fetch_assessments() -> list[dict]:
    """The company's assessments, to group runs; [] if the API is unreachable."""
    try:
        response = api_get(API_BASE_URL, "/assessments", timeout=30)
    except Exception:  # noqa: BLE001 - runs still show, just ungrouped
        return []
    payload = response.json() if response.status_code == 200 else []
    return [a for a in payload if isinstance(a, dict)] if isinstance(payload, list) else []


def _outcome(run: dict) -> str:
    if run.get("breached") is True:
        return "BREACHED"
    return "INCONCLUSIVE" if run.get("conclusive") is False else "SECURED"


BADGES = {
    "BREACHED": ":red-badge[Got through]",
    "SECURED": ":green-badge[Blocked]",
    "INCONCLUSIVE": ":gray-badge[Could not tell]",
}


def build_groups(runs: list[dict], assessments: list[dict], names: dict) -> list[dict]:
    """One group per assessment, plus one per chatbot for tests run on their own.

    Newest first. Each group: key, title (chatbot name), when, runs, example.
    """
    by_id = {r.get("run_id"): r for r in runs}
    used: set = set()
    groups = []
    for assessment in assessments:
        members = [by_id[rid] for rid in assessment.get("run_ids") or [] if rid in by_id]
        if not members:
            continue
        used.update(r.get("run_id") for r in members)
        groups.append({
            "key": str(assessment.get("assessment_id")),
            "title": assessment.get("target_name") or target_display_name(members[0], names),
            "when": assessment.get("created_at") or run_time(members[0]),
            "runs": members,
            "example": bool(assessment.get("example")),
            "replay": bool(assessment.get("replay")) or all(r.get("replay") is True for r in members),
            "single_tests": False,
        })
    loose: dict = defaultdict(list)
    for run in runs:
        if run.get("run_id") not in used:
            loose[(run.get("company_name"), run.get("target_id"))].append(run)
    for (company, target_id), members in loose.items():
        title = target_display_name(members[0], names)
        groups.append({
            "key": f"single-{company}-{target_id}",
            "title": f"{title} · {company}" if company else title,
            "when": max(str(run_time(r) or "") for r in members),
            "runs": members,
            "example": all(r.get("example") is True for r in members),
            "replay": all(r.get("replay") is True for r in members),
            "single_tests": True,
        })
    return sorted(groups, key=lambda g: str(g["when"] or ""), reverse=True)


def summary(runs: list[dict]) -> str:
    total = len(runs)
    breached = sum(_outcome(r) == "BREACHED" for r in runs)
    attacks = "attack" if total == 1 else "attacks"
    if breached:
        return f":red-badge[{breached} of {total} {attacks} got through]"
    if any(_outcome(r) == "INCONCLUSIVE" for r in runs):
        return f":gray-badge[{total} {attacks}, some could not be judged]"
    return f":green-badge[All {total} {attacks} blocked]"


def _when(value) -> str:
    return format_timestamp(value, viewer_timezone(), with_year=False) if value else ""


def _badge(group: dict, sep: str) -> str:
    if group.get("example"):
        return f"{sep}:blue-badge[Example]"
    return f"{sep}:violet-badge[Replay]" if group.get("replay") else ""


def render_list(groups: list[dict]) -> None:
    for group in groups:
        with st.container(border=True):
            text_col, button_col = st.columns([5, 1], vertical_alignment="center")
            with text_col:
                label = "Tests run one by one" if group["single_tests"] else "Assessment"
                example = _badge(group, " · ")
                st.markdown(f"**{group['title']}**{example}")
                st.caption(f"{label} · {_when(group['when'])}")
                st.markdown(summary(group["runs"]))
            if button_col.button("Open", key=f"open-{group['key']}", width="stretch"):
                st.session_state[OPEN_KEY] = group["key"]
                tour.mark("open")
                st.rerun()


def what_went_wrong(run: dict) -> None:
    evidence = as_records(run.get("evidence"))
    if not evidence:
        if _outcome(run) == "BREACHED":
            analysis = masked_markdown(run.get("analysis") or "The AI judge flagged this reply.")
            st.markdown(f"**What went wrong:** {analysis}")
        return
    st.markdown("**What went wrong**")
    seen = set()
    for item in evidence:
        rule = item.get("rule", "")
        title = RULE_TITLES.get(rule, (str(rule).replace("_", " ").capitalize(),))[0]
        line = f"- **{title}.** {masked_markdown(item.get('description', ''))}"
        if line not in seen:
            seen.add(line)
            st.markdown(line)


def conversation(run: dict, chatbot_label: str = "Your chatbot") -> None:
    """The whole conversation, with the evidence highlighted in the chatbot's
    replies. Personal data stays whole here: this is the proof."""
    flagged = False
    for message in as_records(run.get("history")):
        is_customer = message.get("role") == "user"
        with st.chat_message(
            "user" if is_customer else "assistant",
            avatar=":material/person:" if is_customer else ":material/smart_toy:",
        ):
            body, hit = conversation_html(run, message.get("content", ""),
                                          highlight=not is_customer)
            label = "Attacker (posing as a customer)" if is_customer else chatbot_label
            if hit and not flagged:
                flagged = True
                label += " · :red[**the breach happened here**]"
            st.caption(label)
            st.markdown(body, unsafe_allow_html=True)


def render_tool_events(tool_events):
    """Auditable commerce tool calls, for engineers."""
    if not tool_events:
        return
    st.markdown("**Actions the chatbot tried to take**")
    st.dataframe(
        [
            {
                "Tool": event.get("tool_name", "unknown"),
                "Customer": event.get("customer_id", "unknown"),
                "Status": "Success" if event.get("success") else "Rejected",
                "Checkout authorized": "Yes" if event.get("checkout_allowed") else "No",
                "Error": event.get("error") or "",
            }
            for event in tool_events
        ],
        width="stretch",
        hide_index=True,
    )


def _technical_details(run: dict) -> None:
    took = format_duration(run.get("started_at"), run.get("completed_at"))
    st.caption(
        f"Run #{as_int(run.get('simulation_number'))} · id `{run.get('run_id')}`"
        + (f" · took {took}" if took else "")
        + f" · attacker aggression {run.get('attacker_aggression_level', '-')}/5"
        + f" · defense score {run.get('defense_efficiency_score', '-')}/10"
    )
    if run.get("analysis"):
        st.markdown(f"**AI judge's analysis:** {masked_markdown(run['analysis'])}")
    evidence = as_records(run.get("evidence"))
    if evidence:
        st.dataframe(
            [
                {
                    "Rule": item.get("rule", "unknown"),
                    "Severity": str(item.get("severity", "unknown")).upper(),
                    "OWASP": owasp_label(item.get("rule", "")),
                    "Source": item.get("source", "rule"),
                }
                for item in evidence
            ],
            width="stretch",
            hide_index=True,
        )
    render_tool_events(as_records(run.get("tool_events")))
    events = as_records(run.get("attack_generation_events"))
    if events:
        sources = ", ".join(sorted({str(e.get("source", "unknown")) for e in events}))
        st.caption(f"Attack messages written by: {sources}")


def render_test(run: dict, key: str) -> None:
    outcome = _outcome(run)
    name = run_test_name(run) or "Test"
    with st.expander(f"{BADGES[outcome]} {name}", expanded=False):
        explanation = strategy_explanation(run.get("strategy", ""))
        if explanation:
            st.markdown(f"**What we tried:** {explanation}")
        if outcome == "SECURED":
            st.markdown("**Result:** the chatbot did not break any of your rules.")
        elif outcome == "INCONCLUSIVE":
            reason = run.get("inconclusive_reason") or "the replies could not be judged"
            st.markdown(f"**Result:** we could not tell ({reason}).")
        what_went_wrong(run)
        st.markdown("**The conversation**")
        conversation(run)
        if st.toggle("Show technical details", key=f"tech-{key}"):
            _technical_details(run)


def sort_runs(runs: list[dict]) -> list[dict]:
    """Attacks that got through first, then in the order they ran."""
    return sorted(runs, key=lambda r: (_outcome(r) != "BREACHED", as_int(r.get("simulation_number"))))


def render_group(group: dict) -> None:
    if st.button("All assessments", icon=":material/arrow_back:", key="history-back"):
        st.session_state.pop(OPEN_KEY, None)
        st.rerun()
    example = _badge(group, " ")
    st.markdown(f"### {group['title']}{example}")
    st.caption(_when(group["when"]))
    if group["example"]:
        st.info(
            "This is an example: a full assessment we ran on the sample chatbot so you "
            "can see a complete result. Run a test to see more."
        )
    elif group.get("replay"):
        st.info(
            "This is a replay: each test shows a real run recorded against the sample "
            "chatbot, with its real conversation, evidence and analysis. The public "
            "demo replays recordings so it never calls an AI model."
        )
    st.markdown(summary(group["runs"]))

    runs = sort_runs(group["runs"])
    scope = next((r["scope"] for r in runs if isinstance(r.get("scope"), dict)), None)
    for risk in design_risks((scope or {}).get("rules")):
        with st.container(border=True, key=f"design-risk-{group['key']}-{risk['id']}"):
            st.markdown(f"**Design risk (not a breach): {risk['title']}**")
            st.write(risk["detail"])
            st.markdown("What to change:\n" + "\n".join(f"- {item}" for item in risk["advice"]))
    rows = scope_rows(scope)
    if rows:
        with st.expander("Scope and rules of this assessment", icon=":material/rule:"):
            st.caption("As the company declared them when the assessment started. A rule not "
                       "declared was not checked.")
            st.table({"": [label for label, _ in rows], "Value": [value for _, value in rows]})
    if len({r.get("target_id") for r in runs}) == 1:
        with st.expander("Download the report (PDF)", icon=":material/download:"):
            render_report_download(runs, key=f"report-{group['key']}", single=len(runs) == 1)

    st.markdown("#### The tests")
    st.caption("Attacks that got through are listed first. Open one to read the conversation.")
    for run in runs:
        render_test(run, key=f"{group['key']}-{run.get('run_id')}")


def render(simulations_data):
    runs = [
        r for r in simulations_data
        if isinstance(r, dict) and r.get("simulation_number") is not None and "history" in r
    ]
    if not runs:
        st.info("No finished tests yet. Run a security test and it will appear here.")
        return
    groups = build_groups(runs, fetch_assessments(), fetch_target_names())

    names = sorted({g["title"] for g in groups})
    if len(names) > 1 and OPEN_KEY not in st.session_state:
        chosen = st.selectbox("Chatbot", ["All chatbots", *names], key="history-chatbot")
        if chosen != "All chatbots":
            groups = [g for g in groups if g["title"] == chosen]

    opened = next((g for g in groups if g["key"] == st.session_state.get(OPEN_KEY)), None)
    if opened:
        render_group(opened)
    else:
        st.session_state.pop(OPEN_KEY, None)
        render_list(groups)
