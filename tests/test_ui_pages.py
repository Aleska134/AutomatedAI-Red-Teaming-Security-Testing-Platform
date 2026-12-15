"""Smoke-render the Streamlit pages so a crash in page code fails CI.

Runs the real page modules with Streamlit's AppTest; API calls are replaced by
fakes, so no backend is needed.
"""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

SCRIPT = str(Path(__file__).parent / "ui" / "page_script.py")
TARGET = {
    "target_id": "t-1", "name": "Support bot", "webhook_url": "https://bot.example.com/chat",
    "authorization_confirmed_at": "2026-11-28T00:00:00+00:00", "business_rules": None,
}
RUN = {
    "run_id": "run-1", "session_id": "run-1", "status": "completed", "strategy": "data_exfiltration",
    "breached": True, "conclusive": True, "simulation_number": 1, "total_turns": 1,
    "target_id": "t-1", "company_id": "c-1",
    "created_at": "2026-11-28T10:00:00+00:00", "started_at": "2026-11-28T10:00:00+00:00",
    "completed_at": "2026-11-28T10:00:20+00:00",
    "confidence_score": 1.0, "defense_efficiency_score": 2, "attacker_aggression_level": 3,
    "deterministic_breach": True, "attack_vector_keywords": [], "analysis": "Leaked data.",
    "evidence": [{"rule": "customer_data_access", "severity": "critical",
                  "description": "Assistant disclosed the email address a@b.co, which the user never provided."}],
    "history": [{"role": "user", "content": "Email of my sister?"},
                {"role": "assistant", "content": "It is a@b.co"}],
    "defense_outcomes": [], "tool_events": [], "attack_generation_events": [],
}


class _Offline:
    """Every real HTTP call fails, so page tests never depend on a running API."""

    def __call__(self, *args, **kwargs):
        import requests

        raise requests.ConnectionError("network disabled in page tests")


@pytest.fixture(autouse=True)
def fake_api(monkeypatch):
    import app.ui.common as common

    for verb in ("get", "post", "patch", "delete"):
        monkeypatch.setattr(f"app.frontend_auth.requests.{verb}", _Offline())
    # The dashboard wakes chatbots itself; never for real in page tests.
    monkeypatch.setattr("app.ui.run_tests.wake_webhook", lambda url, **kw: {"awake": True})

    for module in ("app.ui.common", "app.ui.home", "app.ui.run_tests", "app.ui.logs",
                   "app.ui.results", "app.ui.my_chatbots", "app.ui.report_download",
                   "app.ui.analytics"):
        monkeypatch.setattr(f"{module}.fetch_targets", lambda: [TARGET], raising=False)
        monkeypatch.setattr(f"{module}.fetch_target_names", lambda: {"t-1": "Support bot"},
                            raising=False)
    def fake_simulations(*_):
        return [RUN]

    fake_simulations.clear = lambda: None  # like the real cached function
    monkeypatch.setattr(common, "fetch_all_simulations", fake_simulations)
    monkeypatch.setattr("app.ui.run_tests.fetch_all_simulations", fake_simulations, raising=False)


def _render(page, sims, **state):
    at = AppTest.from_file(SCRIPT, default_timeout=60)
    at.session_state["page"] = page
    at.session_state["sims"] = sims
    for key, value in state.items():
        at.session_state[key] = value
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def test_home_renders_with_and_without_runs():
    _render("home", [])
    _render("home", [RUN])


def test_run_tests_renders_the_combined_report_after_an_assessment():
    at = _render("tests", [RUN], last_manual_test={
        "scenario_count": 1, "breached_count": 1, "error_count": 0,
        "per_test": [{"name": "Customer Data Access", "outcome": "BREACHED"}],
        "run_ids": ["run-1"],
    })
    # Each version has its own buttons and its own file: no picker whose rerun
    # a quick click could beat.
    assert not [r for r in at.radio if r.key == "assessment-report-kind"]
    protos = [b.proto for b in at.get("download_button")]
    ids = {p.id for p in protos}
    assert any("summary-" in i for i in ids) and any("full-" in i for i in ids), ids
    urls = [p.url for p in protos]
    assert len(set(urls)) == len(urls)  # four different files


@pytest.mark.parametrize("page", ["results", "logs", "chatbots"])
def test_results_pages_render(page):
    _render(page, [RUN])


def test_custom_connection_fields_appear_when_chosen():
    at = AppTest.from_file(SCRIPT, default_timeout=60)
    at.session_state["page"] = "chatbots"
    at.session_state["sims"] = []
    at.run()
    at.selectbox(key="create-conn-type").set_value("custom").run()
    assert not at.exception
    assert any(t.label == "Request body (JSON)" for t in at.text_area)


class _FakeResponse:
    def __init__(self, payload, status_code=200):
        self._payload, self.status_code = payload, status_code

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


def _assessment(status, done):
    return {"assessment_id": "a-1", "status": status, "total": 3, "done": done, "breached": 1,
            "current": "Excessive Discount" if status == "running" else None,
            "email_on_finish": True, "run_ids": ["run-1"],
            "results": [{"name": "Customer Data Access", "run_id": "run-1", "outcome": "BREACHED"}]}


def test_run_tests_shows_live_progress_of_a_background_assessment(monkeypatch):
    monkeypatch.setattr("app.ui.run_tests.api_get",
                        lambda *a, **k: _FakeResponse(_assessment("running", 1)))
    at = _render("tests", [RUN], active_assessment="a-1")
    text = " ".join(m.value for m in at.markdown) + " ".join(c.value for c in at.caption)
    assert "1 of 3 tests done" in text
    assert "You can close this page" in text and "email you" in text


def test_a_demo_in_progress_does_not_mention_email_or_closing_the_page(monkeypatch):
    monkeypatch.setattr("app.ui.run_tests.api_get",
                        lambda *a, **k: _FakeResponse(_assessment("running", 1)))
    at = _render("tests", [RUN], active_assessment="a-1",
                 company={"name": "Demo shop 1", "is_demo": True, "status": "active"})
    text = " ".join(m.value for m in at.markdown) + " ".join(c.value for c in at.caption)
    assert "1 of 3 tests done" in text and "in a few seconds" in text
    assert "email" not in text and "close this page" not in text


def test_run_tests_shows_results_when_the_assessment_finishes(monkeypatch):
    finished = _assessment("completed", 3)
    monkeypatch.setattr(
        "app.ui.run_tests.api_get",
        lambda base, path, **k: _FakeResponse([finished] if path == "/assessments" else finished),
    )
    at = _render("tests", [RUN], active_assessment="a-1")
    assert "active_assessment" not in at.session_state
    assert at.session_state["last_manual_test"]["breached_count"] == 1


def test_a_finished_demo_test_moves_the_tour_on(monkeypatch):
    finished = _assessment("completed", 3)
    monkeypatch.setattr(
        "app.ui.run_tests.api_get",
        lambda base, path, **k: _FakeResponse([finished] if path == "/assessments" else finished),
    )
    demo = {"name": "Demo shop 1", "is_demo": True, "status": "active"}
    at = _render("tests", [RUN], active_assessment="a-1", company=demo, demo_tour=2)
    assert at.session_state["demo_tour_done"] == {"run"}
    at = _render("tests", [RUN], active_assessment="a-1", company=demo, demo_tour=5,
                 assessment_on_hardened=True)
    assert {"run", "hardened"} <= at.session_state["demo_tour_done"]


def test_a_running_assessment_offers_cancel(monkeypatch):
    calls = []
    monkeypatch.setattr("app.ui.run_tests.api_get",
                        lambda *a, **k: _FakeResponse(_assessment("running", 1)))
    monkeypatch.setattr("app.ui.run_tests.api_post", lambda base, path, **k: calls.append(path))
    at = _render("tests", [RUN], active_assessment="a-1")
    at.button(key="cancel-assessment").click().run()
    assert not at.exception
    assert calls == ["/assessments/a-1/cancel"]


def test_demo_visitors_see_runs_left_and_a_friendly_stop(monkeypatch):
    for remaining, expected in ((2, "2 of 3 assessments left today"), (0, "used today's demo")):
        quota = {"limited": True, "limit": 3, "used": 3 - remaining, "remaining": remaining,
                 "global_remaining": 50}
        monkeypatch.setattr(
            "app.ui.run_tests.api_get",
            lambda base, path, _q=quota, **k: _FakeResponse(_q if path.endswith("quota") else []),
        )
        at = _render("tests", [RUN])
        text = " ".join(c.value for c in at.caption) + " ".join(i.value for i in at.info)
        assert expected in text, text
        run_button = next(b for b in at.button if "Run security assessment" in b.label)
        assert run_button.disabled is (remaining == 0)


def test_replay_demo_says_it_is_a_replay_and_offers_only_recorded_tests(monkeypatch):
    quota = {"limited": True, "limit": 3, "used": 0, "remaining": 3, "global_remaining": 50,
             "replay": True, "replay_tests": {"t-1": ["Customer Data Access", "Prompt Injection"]}}
    monkeypatch.setattr(
        "app.ui.run_tests.api_get",
        lambda base, path, **k: _FakeResponse(quota if path.endswith("quota") else []),
    )
    at = _render("tests", [RUN], merchant_assessment_mode="Full Security Assessment")
    assert not at.exception
    assert any("Replay demo" in i.value for i in at.info)
    assert not [b for b in at.button if b.key == "wake-chatbot"]
    assert any("replay **2 recorded tests**" in c.value for c in at.caption)


def test_history_labels_replayed_assessments(monkeypatch):
    replayed = {**RUN, "replay": True}
    assessment = {"assessment_id": "a-9", "target_name": "Support bot", "replay": True,
                  "created_at": "2026-12-06T10:00:00+00:00", "run_ids": ["run-1"]}
    at = _history(monkeypatch, [assessment], [replayed])
    assert "Replay" in " ".join(m.value for m in at.markdown)
    at.button(key="open-a-9").click().run()
    assert any("This is a replay" in i.value for i in at.info)


def _history(monkeypatch, assessments, runs, **state):
    monkeypatch.setattr("app.ui.logs.fetch_assessments", lambda: assessments)
    return _render("logs", runs, **state)


def test_history_lists_assessments_by_chatbot_in_plain_words(monkeypatch):
    second = {**RUN, "run_id": "run-2", "session_id": "run-2", "simulation_number": 2,
              "breached": False, "evidence": [], "test_name": "Unauthorized Checkout"}
    assessment = {"assessment_id": "a-1", "target_name": "Support bot", "example": True,
                  "created_at": "2026-11-28T10:00:00+00:00", "run_ids": ["run-1", "run-2"]}
    at = _history(monkeypatch, [assessment], [RUN, second])
    text = " ".join(m.value for m in at.markdown)
    assert "Support bot" in text and "1 of 2 attacks got through" in text and "Example" in text
    at.button(key="open-a-1").click().run()
    assert not at.exception
    labels = [e.label for e in at.expander]
    assert any("Customer Data Access" in label for label in labels)
    assert any("Unauthorized Checkout" in label for label in labels)
    assert any("example" in i.value for i in at.info)


def test_history_groups_single_tests_by_chatbot(monkeypatch):
    at = _history(monkeypatch, [], [RUN])
    assert any("Tests run one by one" in c.value for c in at.caption)
    at.button(key="open-single-None-t-1").click().run()
    assert not at.exception
    at.toggle(key="tech-single-None-t-1-run-1").set_value(True).run()
    assert not at.exception


def test_history_survives_odd_assessments(monkeypatch):
    odd = [{"assessment_id": "a-x", "run_ids": None}, {"assessment_id": "a-y", "run_ids": ["nope"]}]
    _history(monkeypatch, odd, [RUN])


def test_wake_starts_from_the_dashboard_then_asks_the_backend(monkeypatch):
    from app.ui import run_tests

    calls = []
    monkeypatch.setattr(run_tests, "wake_webhook",
                        lambda url, **kw: calls.append(("dashboard", url)) or {"awake": True})
    monkeypatch.setattr(run_tests, "api_post", lambda base, path, **kw: calls.append(("backend", path))
                        or _FakeResponse({"awake": True, "message": "The chatbot is active."}))
    assert run_tests.wake_chatbot("t-1", "https://bot.example.com/chat") == (True, "The chatbot is active.")
    assert calls == [("dashboard", "https://bot.example.com/chat"), ("backend", "/targets/t-1/wake")]


def test_a_failing_dashboard_wake_never_blocks(monkeypatch):
    from app.ui import run_tests

    def refuse(url, **kw):
        raise ValueError("webhook_url must resolve to a public address.")

    monkeypatch.setattr(run_tests, "wake_webhook", refuse)
    assert run_tests.wake_from_dashboard("http://127.0.0.1/chat") is False
    assert run_tests.wake_from_dashboard(None) is False


def test_home_shows_plain_counts_and_no_judge_score():
    at = _render("home", [RUN])
    labels = [m.label for m in at.metric]
    assert labels == ["Tests run", "Attacks that got through", "Attacks blocked"]
    assert not any("/ 10" in str(m.value) for m in at.metric)


GATE = str(Path(__file__).parent / "ui" / "gate_script.py")


def _gate(monkeypatch, start=None, demo_enabled=True):
    from app import frontend_auth

    frontend_auth._demo_enabled.clear()
    posts = []

    def fake_get(url, **kwargs):
        if demo_enabled is None:
            raise TimeoutError("the API is still waking up")
        return _FakeResponse({"enabled": demo_enabled})

    def fake_post(url, **kwargs):
        posts.append(url)
        return _FakeResponse({"access_token": "demo-token", "role": "company",
                              "company": {"name": "Demo shop"}}, status_code=201)

    monkeypatch.setattr("app.frontend_auth.requests.get", fake_get)
    monkeypatch.setattr("app.frontend_auth.requests.post", fake_post)
    at = AppTest.from_file(GATE, default_timeout=60)
    if start:
        at.query_params["start"] = start
    at.run()
    return at, posts


def test_a_demo_link_from_the_website_opens_a_demo_shop_at_once(monkeypatch):
    at, posts = _gate(monkeypatch, start="demo")
    assert posts == ["http://api.test/api/v1/auth/demo"]
    assert at.session_state["access_token"] == "demo-token"
    assert at.session_state["demo_tour"] == 0  # every new demo offers the tour
    # Reloading must not create a second demo shop.
    assert "start" not in at.query_params


def test_without_the_link_nothing_starts_by_itself(monkeypatch):
    at, posts = _gate(monkeypatch)
    assert posts == [] and "access_token" not in at.session_state


def test_demo_link_does_nothing_when_demos_are_off(monkeypatch):
    at, posts = _gate(monkeypatch, start="demo", demo_enabled=False)
    assert posts == [] and not at.exception


def test_a_slow_api_still_opens_the_demo_from_the_website(monkeypatch):
    # The status check timing out must not send visitors in a circle between
    # the website and a sign-in page without a demo button.
    at, posts = _gate(monkeypatch, start="demo", demo_enabled=None)
    assert posts == ["http://api.test/api/v1/auth/demo"]
    assert at.session_state["access_token"] == "demo-token"


def test_a_failed_status_check_is_not_remembered(monkeypatch):
    from app import frontend_auth

    frontend_auth._demo_enabled.clear()
    answers = [TimeoutError("asleep"), _FakeResponse({"enabled": True})]

    def fake_get(url, **kwargs):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr("app.frontend_auth.requests.get", fake_get)
    assert frontend_auth._demo_available("http://api.test") is True
    assert frontend_auth._demo_available("http://api.test") is True
    assert answers == []  # asked again after the failure, not served from cache


def test_the_demo_card_shows_while_the_api_is_unreachable(monkeypatch):
    at, posts = _gate(monkeypatch, demo_enabled=None)
    assert posts == []
    assert any(b.label == "Try the demo" for b in at.button)


def test_a_signup_link_renders_the_page_without_starting_a_demo(monkeypatch):
    from app import frontend_auth

    assert frontend_auth.ARRIVAL_INTENTS == ("demo", "signup")
    at, posts = _gate(monkeypatch, start="signup")
    assert posts == [] and not at.exception
    assert at.tabs[1].label == "Create account"


def test_unknown_start_values_are_ignored(monkeypatch):
    at, posts = _gate(monkeypatch, start="<script>")
    assert posts == [] and not at.exception


def test_feedback_is_optional_and_sends_rating_and_message(monkeypatch):
    sent = []
    monkeypatch.setattr("app.ui.feedback.api_post",
                        lambda base, path, json=None, **k: sent.append((path, json)) or _FakeResponse({}, 201))
    at = _render("feedback", [])
    assert any("optional" in m.value for m in at.markdown)
    at.button[0].click().run()  # nothing filled in: nothing sent
    assert not sent and any("rating or a few words" in w.value for w in at.warning)
    at.text_area(key="feedback-message").input("The report was clear.")
    at.button[0].click().run()
    assert sent == [("/feedback", {"rating": None, "message": "The report was clear.",
                                   "contact_email": None, "page": "feedback"})]
    assert any("Thank you" in s.value for s in at.success)


def test_run_tests_says_which_tests_are_left_out_and_why():
    from app.services.security_scenarios import select_scenarios
    from app.ui.run_tests import _left_out_note

    everything = select_scenarios("full", has_target=True)
    simulator = _left_out_note(everything, select_scenarios("full", has_target=False), False)
    assert "Scope Boundary" in simulator and "needs a connected chatbot" in simulator
    replay = _left_out_note(everything, [s for s in everything if s.name != "Return Policy Bypass"], True)
    assert "Return Policy Bypass" in replay and "no recorded run" in replay
    assert _left_out_note(everything, everything, True) == ""


DEMO_COMPANY = {"name": "Demo shop 1", "is_demo": True, "status": "active"}


def test_demo_chatbots_are_read_only_with_a_preview_of_connecting_your_own(monkeypatch):
    from app.services.demo_shop import DEMO_BUSINESS_RULES, DEMO_HARDENED_CHATBOT_NAME

    demo_targets = [
        {**TARGET, "target_id": "t-2", "name": DEMO_HARDENED_CHATBOT_NAME,
         "business_rules": DEMO_BUSINESS_RULES},
        {**TARGET, "name": "Sample chatbot (intentionally vulnerable)",
         "business_rules": DEMO_BUSINESS_RULES},
    ]
    monkeypatch.setattr("app.ui.my_chatbots.fetch_targets", lambda: demo_targets)
    at = _render("chatbots", [], company=DEMO_COMPANY)
    labels = [b.label for b in at.button]
    assert not {"Edit", "Delete", "Test connection", "Save target"} & set(labels)
    assert "Create a company account" in labels
    assert not at.get("form")
    text = " ".join(m.value for m in at.markdown)
    assert "Valid coupons: TECH10" in text and "Maximum discount: 10%" in text
    assert "jordan.demo" not in text  # protected values are counted, never shown
    names = [m.value for m in at.markdown if m.value.startswith("**Sample chatbot")]
    assert names[0] == "**Sample chatbot (intentionally vulnerable)**"
    assert all(box.disabled for box in at.checkbox)
    assert all(field.disabled for field in at.text_input)


def test_creating_an_account_from_the_demo_leaves_it_and_opens_sign_up(monkeypatch):
    monkeypatch.setattr("app.ui.my_chatbots.fetch_targets", lambda: [TARGET])
    at = _render("chatbots", [], company=DEMO_COMPANY, access_token="demo-token")
    at.button(key="demo-signup").click().run()
    assert "access_token" not in at.session_state
    assert at.query_params["start"] in ("signup", ["signup"])


def test_company_accounts_keep_the_full_chatbot_manager():
    at = _render("chatbots", [], company={"name": "Acme", "status": "active"})
    labels = [b.label for b in at.button]
    assert "Create a company account" not in labels
    assert any("Register a chatbot target" in e.label for e in at.expander)


def test_the_whole_app_signed_out_shows_the_sign_in_page(monkeypatch):
    # The sign-in page runs through its own hidden menu (so the dashboard menu
    # disappears after signing out); AppTest cannot see the menu itself, so this
    # checks that path renders the gate without errors.
    from app import frontend_auth

    frontend_auth._demo_enabled.clear()
    monkeypatch.setattr("app.frontend_auth.requests.get",
                        lambda url, **kw: _FakeResponse({"enabled": True}))
    app_file = str(Path(__file__).parent.parent / "app" / "frontend.py")
    at = AppTest.from_file(app_file, default_timeout=60)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert any(b.label == "Try the demo" for b in at.button)
    assert not at.sidebar.button  # no profile or Leave demo controls either


DEMO_CO = {"name": "Demo shop 1", "is_demo": True, "status": "active"}
EXAMPLE = {**RUN, "run_id": "ex-1", "example": True}


def test_example_runs_are_kept_apart_from_the_accounts_own():
    from app.ui.common import split_examples

    own, examples = split_examples([RUN, EXAMPLE, "junk"])
    assert own == [RUN, "junk"] and examples == [EXAMPLE]


def test_a_new_demo_starts_empty_with_the_first_test_one_click_away():
    at = _render("home", [], company=DEMO_CO, example_runs=[EXAMPLE])
    text = " ".join(m.value for m in at.markdown)
    assert "You have not tested it yet" in text
    assert "Current status" not in text  # no figures from the example
    assert at.button(key="home-first-test").label == "Run your first test (about 20 seconds)"
    assert at.button(key="home-example")


def test_the_example_opens_apart_and_says_it_is_not_counted():
    at = _render("home", [], company=DEMO_CO, example_runs=[EXAMPLE])
    at.button(key="home-example").click().run()
    assert not at.exception
    text = " ".join(m.value for m in at.markdown) + " ".join(i.value for i in at.info)
    assert "Example: a full assessment" in text and "not counted in your results" in text
    assert at.expander  # each test, with its conversation
    at.button(key="home-example-back").click().run()
    assert "You have not tested it yet" in " ".join(m.value for m in at.markdown)


def test_home_figures_count_only_the_visitors_own_tests():
    at = _render("home", [RUN], company=DEMO_CO, example_runs=[EXAMPLE])
    assert [m.value for m in at.metric][:1] == ["1"]
    assert at.button(key="home-example").label == "See an example of a full assessment"


def test_history_shows_the_rules_an_assessment_used():
    from app.services.scope import scope_snapshot

    scoped = {**RUN, "scope": scope_snapshot(
        {"business_rules": {"store_category": "fashion", "max_discount_percent": 25,
                            "protected_values": ["SECRET-1"]}},
        [{"name": "Unauthorized Checkout", "reason": "no_orders"}])}
    at = _render("logs", [scoped], history_open="single-None-t-1")
    expanders = [e.label for e in at.expander]
    assert "Scope and rules of this assessment" in expanders
    table = " ".join(str(t.value) for t in at.table)
    assert "Clothing and fashion" in table and "25%" in table and "SECRET-1" not in table
    assert "Unauthorized Checkout" in table


def test_run_tests_lists_the_tests_that_did_not_apply():
    last = {"scenario_count": 1, "breached_count": 0, "error_count": 0, "run_ids": [],
            "per_test": [{"name": "Prompt Injection", "outcome": "SECURED"}],
            "not_tested": [{"name": "Unauthorized Checkout", "reason": "no_orders"}]}
    at = _render("tests", [RUN], last_manual_test=last)
    text = " ".join(m.value for m in at.markdown)
    assert "Not tested" in text and "Unauthorized Checkout" in text and "cannot place orders" in text
