"""The demo's guided tour: offered on every new demo, skippable, ends with a choice."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

from app.frontend_auth import TOUR_STATE_KEY

SCRIPT = str(Path(__file__).parent / "ui" / "tour_script.py")
DEMO = {"name": "Demo shop 1", "is_demo": True, "status": "active"}


def _tour(step, here="home", company=DEMO, **state):
    at = AppTest.from_file(SCRIPT, default_timeout=30)
    at.session_state["company"] = company
    at.session_state["here"] = here
    if step is not None:
        at.session_state[TOUR_STATE_KEY] = step
    for key, value in state.items():
        at.session_state[key] = value
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def _text(at):
    return " ".join(m.value for m in at.markdown) + " ".join(c.value for c in at.caption)


def test_a_new_demo_is_offered_the_tour_and_can_start_it():
    at = _tour(0)
    assert "Want a 2-minute tour?" in _text(at)
    at.button(key="tour-start").click().run()
    assert at.session_state[TOUR_STATE_KEY] == 1
    assert "This is your starting point" in _text(at)


def test_the_tour_can_be_skipped_from_any_step():
    for step in (0, 1, 3):
        at = _tour(step, here="tests" if step == 3 else "home")
        at.button(key=f"tour-skip-{step}").click().run()
        assert TOUR_STATE_KEY not in at.session_state
        assert not at.button


def test_step_two_waits_for_the_test_then_moves_on_by_itself():
    at = _tour(2, here="tests")
    assert "starts by itself when the test finishes" in _text(at)
    assert not [b for b in at.button if b.key == "tour-next-2"]
    done = _tour(2, here="tests", last_manual_test={"run_ids": ["r-1"]})
    assert done.session_state[TOUR_STATE_KEY] == 3
    assert "Download the report" in _text(done)
    assert any("test finished" in t.value for t in done.toast)


def test_a_step_for_another_page_points_there():
    at = _tour(4, here="home")
    assert "continues on" in _text(at) and "Results" in _text(at)
    assert at.button(key="tour-goto-4")


def test_the_compare_step_shows_on_run_tests_too():
    at = _tour(5, here="tests")
    assert "Compare with the hardened chatbot" in _text(at)
    assert "continues on" not in _text(at)


def test_the_end_offers_an_account_or_more_exploring():
    at = _tour(6, here="results")
    labels = [b.label for b in at.button]
    assert labels == ["Create a company account", "Keep exploring"]
    at.button(key="tour-explore").click().run()
    assert TOUR_STATE_KEY not in at.session_state

    at = _tour(6, here="results", access_token="demo-token")
    at.button(key="tour-signup").click().run()
    assert "access_token" not in at.session_state
    assert at.query_params["start"] in ("signup", ["signup"])


def test_company_accounts_never_see_the_tour():
    at = _tour(1, company={"name": "Acme", "status": "active"})
    assert not at.button and not at.markdown


def test_leaving_the_demo_ends_the_tour():
    import streamlit as st

    from app.frontend_auth import logout

    st.session_state[TOUR_STATE_KEY] = 3
    logout()
    assert TOUR_STATE_KEY not in st.session_state
