"""The demo's guided tour: a panel that stays in view, steps that move on when the
visitor does them, markers next to the controls, and a recap at the end."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

from app.frontend_auth import TOUR_DONE_KEY, TOUR_MIN_KEY, TOUR_STATE_KEY

SCRIPT = str(Path(__file__).parent / "ui" / "tour_script.py")
DEMO = {"name": "Demo shop 1", "is_demo": True, "status": "active"}


def _tour(step, here="home", company=DEMO, done=None, **state):
    at = AppTest.from_file(SCRIPT, default_timeout=30)
    at.session_state["company"] = company
    at.session_state["here"] = here
    if step is not None:
        at.session_state[TOUR_STATE_KEY] = step
    if done is not None:
        at.session_state[TOUR_DONE_KEY] = set(done)
    for key, value in state.items():
        at.session_state[key] = value
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def _text(at):
    return " ".join(m.value for m in at.markdown) + " ".join(c.value for c in at.caption)


def _keys(at):
    return [b.key for b in at.button]


def test_a_new_demo_is_offered_the_tour_and_can_start_it():
    at = _tour(0)
    assert "Want a 2-minute tour?" in _text(at)
    assert "stays here while you scroll" in _text(at)
    at.button(key="tour-start").click().run()
    assert at.session_state[TOUR_STATE_KEY] == 1
    assert "Your overview" in _text(at)


def test_the_panel_lists_what_is_done_and_what_is_left():
    text = _text(_tour(3, here="tests", done={"run"}))
    assert "~~See the overview~~" in text and "~~Run a test~~" in text
    assert "**Download the report**" in text
    assert "Read the evidence" in text and "~~Read the evidence~~" not in text


def test_the_tour_can_be_skipped_from_any_step():
    for step in (0, 1, 3):
        at = _tour(step, here="tests" if step == 3 else "home")
        at.button(key=f"tour-skip-{step}").click().run()
        assert TOUR_STATE_KEY not in at.session_state
        assert not at.button


def test_action_steps_wait_for_the_action_not_for_a_next_button():
    at = _tour(2, here="tests")
    assert "tour-next-2" in _keys(at)  # "Skip step", the way out
    assert at.button(key="tour-next-2").label == "Skip step"
    assert not [b for b in at.button if b.label == "Next"]


def test_each_action_moves_the_tour_on_by_itself_with_a_toast():
    cases = [
        (2, "tests", {"run"}, 3, "download the report"),
        (3, "tests", {"run", "download"}, 4, "read the evidence"),
        (4, "results", {"run", "download", "open"}, 5, "test the hardened chatbot"),
    ]
    for step, here, done, expected, toast in cases:
        at = _tour(step, here=here, done=done)
        assert at.session_state[TOUR_STATE_KEY] == expected
        assert any(toast in t.value for t in at.toast), [t.value for t in at.toast]


def test_the_download_button_reports_only_while_the_tour_waits_for_it():
    assert _tour(3, here="tests").session_state["listening_download"] is True
    assert _tour(2, here="tests").session_state["listening_download"] is False


def test_back_to_an_action_step_means_doing_it_again():
    at = _tour(3, here="tests", done={"run"})
    at.button(key="tour-back-3").click().run()
    assert at.session_state[TOUR_STATE_KEY] == 2
    assert "run" not in at.session_state[TOUR_DONE_KEY]


def test_a_step_for_another_page_offers_to_go_there():
    at = _tour(4, here="home")
    assert at.button(key="tour-goto-4").label == "Go to Results"
    at = _tour(5, here="results")
    assert at.button(key="tour-goto-5").label == "Go to Run tests"


def test_markers_point_at_the_control_the_step_needs():
    def markers(step, here, done=()):
        at = _tour(step, here=here, done=done, markers=[
            "run", "target-hardened", "run-hardened", "download", "history", "compare"])
        return [m.value for m in at.markdown if "tour-marker" in m.value]

    assert len(markers(2, "tests")) == 1 and "press this button" in markers(2, "tests")[0]
    assert "download" in markers(3, "tests", {"run"})[0]
    assert "History" in markers(4, "results", {"run", "download"})[0]
    step_5 = markers(5, "tests", {"run", "download", "open"})
    assert len(step_5) == 2 and "hardened" in step_5[0]
    assert "Compare" in markers(5, "results", {"run", "download", "open", "hardened"})[0]
    assert markers(6, "results") == []


def test_results_opens_on_the_tab_the_step_needs():
    assert _tour(4, here="results").session_state["results_tab"] == "History"
    assert _tour(5, here="results").session_state["results_tab"] == "History"
    at = _tour(5, here="results", done={"hardened"})
    assert at.session_state["results_tab"] == "Compare chatbots"
    assert at.session_state["analytics_view"] == "Compare two chatbots"
    assert _tour(None, here="results").session_state["results_tab"] is None


def test_after_the_hardened_test_the_tour_can_finish():
    at = _tour(5, here="results", done={"run", "download", "open", "hardened"})
    assert "side by side" in _text(at)
    at.button(key="tour-finish").click().run()
    assert at.session_state[TOUR_STATE_KEY] == 6


def test_the_tour_is_in_the_sidebar_and_in_a_phone_bar():
    at = _tour(2, here="tests")
    side = [b.key for b in at.sidebar.button]
    assert side == ["tour-next-2", "tour-back-2", "tour-skip-2"]  # no fold on a computer
    main = [b.key for b in at.main.button]
    assert "m-tour-fold" in main and "m-tour-next-2" in main
    # Both copies do the same thing.
    at.button(key="m-tour-next-2").click().run()
    assert at.session_state[TOUR_STATE_KEY] == 3


def test_the_phone_bar_folds_into_a_button_and_back():
    at = _tour(2, here="tests")
    at.button(key="m-tour-fold").click().run()
    assert at.session_state[TOUR_MIN_KEY] is True
    main = [b.key for b in at.main.button]
    assert main == ["m-tour-unfold"]
    assert at.button(key="m-tour-unfold").label == "Tour · step 2 of 5"
    assert "tour-next-2" in [b.key for b in at.sidebar.button]  # the sidebar stays
    at.button(key="m-tour-unfold").click().run()
    assert TOUR_MIN_KEY not in at.session_state


def test_the_end_recaps_where_things_are_and_offers_an_account():
    at = _tour(6, here="results")
    assert "Results › History" in _text(at) and "My chatbots" in _text(at)
    labels = [b.label for b in at.sidebar.button]
    assert labels == ["Create a company account", "Keep exploring"]
    at.button(key="tour-explore").click().run()
    assert TOUR_STATE_KEY not in at.session_state

    at = _tour(6, here="results", access_token="demo-token")
    at.button(key="tour-signup").click().run()
    assert "access_token" not in at.session_state
    assert at.query_params["start"] in ("signup", ["signup"])


def test_company_accounts_never_see_the_tour():
    at = _tour(1, company={"name": "Acme", "status": "active"}, markers=["run"])
    assert not at.button and not at.markdown
    assert at.session_state["results_tab"] is None


def test_leaving_the_demo_ends_the_tour():
    import streamlit as st

    from app.frontend_auth import logout

    st.session_state[TOUR_STATE_KEY] = 3
    st.session_state[TOUR_DONE_KEY] = {"run"}
    logout()
    assert TOUR_STATE_KEY not in st.session_state and TOUR_DONE_KEY not in st.session_state


def test_going_straight_to_run_tests_skips_to_the_run_step():
    at = _tour(1, here="tests")
    assert at.session_state[TOUR_STATE_KEY] == 2
