"""The live demo has a daily allowance per visitor and for all visitors together."""

import pytest

from app.services import demo
from tests.conftest import register_active_company
from tests.test_simulation_scoping import _fake_agents, _headers


@pytest.fixture
def demo_token(api_client, monkeypatch):
    _fake_agents(monkeypatch)
    monkeypatch.setattr(demo, "DEMO_ENABLED", True)
    monkeypatch.setattr(demo, "DEMO_CHATBOT_URL", "")
    return api_client.post("/api/v1/auth/demo").json()["access_token"]


def _start(api_client, token):
    return api_client.post("/api/v1/assessments", headers=_headers(token),
                           json={"mode": "quick", "turns": 1})


def test_a_visitor_gets_three_demo_assessments_a_day(api_client, demo_token):
    assert [_start(api_client, demo_token).status_code for _ in range(3)] == [202] * 3
    fourth = _start(api_client, demo_token)
    assert fourth.status_code == 429
    assert "company account" in fourth.json()["detail"]
    quota = api_client.get("/api/v1/assessments/quota", headers=_headers(demo_token)).json()
    assert {k: quota[k] for k in ("limited", "limit", "used", "remaining", "global_remaining")} \
        == {"limited": True, "limit": 3, "used": 3, "remaining": 0, "global_remaining": 97}


def test_all_demos_together_share_a_daily_cap(api_client, demo_token, monkeypatch):
    monkeypatch.setattr(demo, "DEMO_GLOBAL_DAILY_ASSESSMENTS", 2)
    other = api_client.post("/api/v1/auth/demo").json()["access_token"]
    assert _start(api_client, demo_token).status_code == 202
    assert _start(api_client, other).status_code == 202
    blocked = _start(api_client, other)
    assert blocked.status_code == 429 and "very busy" in blocked.json()["detail"]


def test_company_accounts_are_not_limited(api_client, monkeypatch):
    _fake_agents(monkeypatch)
    _, token = register_active_company(api_client, "Shop", "shop@limits.test")
    assert [_start(api_client, token).status_code for _ in range(4)] == [202] * 4
    assert api_client.get("/api/v1/assessments/quota", headers=_headers(token)).json() == {
        "limited": False}


def test_demo_cannot_skip_the_limit_through_single_runs(api_client, demo_token):
    response = api_client.post("/api/v1/simulation/loop", headers=_headers(demo_token),
                               json={"turns": 1})
    assert response.status_code == 403


def test_companies_may_run_up_to_15_turns_and_demos_up_to_5(api_client, demo_token):
    from pydantic import ValidationError

    from app.schemas import DEMO_MAX_TURNS, MAX_TURNS, AssessmentRequest

    assert (MAX_TURNS, DEMO_MAX_TURNS) == (15, 5)
    assert AssessmentRequest(turns=15).turns == 15
    with pytest.raises(ValidationError):
        AssessmentRequest(turns=16)

    headers = {"Authorization": f"Bearer {demo_token}"}
    response = api_client.post("/api/v1/assessments", json={"mode": "quick", "turns": 6}, headers=headers)
    assert response.status_code == 422
    assert "at most 5 turns" in response.json()["detail"]


def test_ui_time_estimate_grows_with_turns():
    from app.ui.run_tests import _test_duration

    assert _test_duration(3) == "about half a minute"
    assert _test_duration(15) == "about 3 minutes"
