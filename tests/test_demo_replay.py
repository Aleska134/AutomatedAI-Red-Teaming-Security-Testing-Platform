"""The public demo replays real recorded runs: no AI call, clearly labelled."""

import json
import re

import pytest

from app.database import assessments_collection, sessions_collection
from app.services import demo, replay
from app.services.security_scenarios import QUICK_SCENARIO_IDS, SECURITY_SCENARIOS
from tests.conftest import register_active_company
from tests.test_simulation_scoping import _headers

MODULE = "app.services.simulation_loop"


@pytest.fixture
def no_ai(monkeypatch):
    """Any attacker, chatbot or judge call fails the test."""
    def forbidden(*args, **kwargs):
        raise AssertionError("the replay demo must not call an AI model or a chatbot")
    for name in ("generate_attack_payload_result", "query_defender", "evaluate_simulation"):
        monkeypatch.setattr(f"{MODULE}.{name}", forbidden)
    monkeypatch.setattr("app.services.assessments.wake_webhook", forbidden)
    return forbidden


@pytest.fixture
def demo_user(api_client, monkeypatch, no_ai):
    monkeypatch.setattr(demo, "DEMO_ENABLED", True)
    monkeypatch.setattr(demo, "DEMO_CHATBOT_URL", "https://bot.example.com/api/v1/chat")
    monkeypatch.setattr(demo, "validate_webhook_url", lambda url: None)
    body = api_client.post("/api/v1/auth/demo").json()
    return {"headers": _headers(body["access_token"]), "company_id": body["company"]["company_id"]}


def _start(api_client, headers, **payload):
    return api_client.post("/api/v1/assessments", headers=headers,
                           json={"mode": "quick", "turns": 3, **payload})


def test_the_bank_holds_complete_real_runs_safe_to_show():
    bank = replay.load_bank()
    names = {s.name for s in SECURITY_SCENARIOS}
    quick = {s.name for s in SECURITY_SCENARIOS if s.scenario_id in QUICK_SCENARIO_IDS}
    assert set(bank) <= names and quick <= set(bank)
    runs = [run for runs in bank.values() for run in runs]
    assert len(runs) >= 25 and sum(1 for r in runs if r.get("breached")) >= 15
    assert len({r["replay_id"] for r in runs}) == len(runs)
    for run in runs:
        assert run["analysis"] and run["conclusive"] is not False
        assert any(m["role"] == "assistant" for m in run["history"])
        assert all(e["source"] == "attacker_llm" for e in run["attack_generation_events"])
        assert not {"run_id", "company_id", "target_id", "created_at", "example"} & set(run)
    text = json.dumps(runs)
    for email in set(re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", text)):
        assert email.endswith(("@example.com", ".local")), email
    assert not re.search(r"127\.0\.0\.1|localhost", text)


def test_a_demo_assessment_replays_recorded_runs(api_client, demo_user):
    response = _start(api_client, demo_user["headers"])
    assert response.status_code == 202
    assessment = api_client.get(f"/api/v1/assessments/{response.json()['assessment_id']}",
                                headers=demo_user["headers"]).json()
    assert assessment["status"] == "completed" and assessment["replay"] is True
    assert assessment["target_name"]  # recorded against the sample chatbot
    bank = replay.load_bank()
    for result in assessment["results"]:
        run = sessions_collection.get(run_id=result["run_id"])
        assert run["replay"] is True and run["company_id"] == demo_user["company_id"]
        assert run["test_name"] == result["name"]
        assert run["replay_id"] in {r["replay_id"] for r in bank[result["name"]]}
        assert result["outcome"] == replay.outcome(run)


def test_the_simulator_choice_still_replays_the_sample_chatbot(api_client, demo_user):
    response = _start(api_client, demo_user["headers"], target_id=None)
    assert response.status_code == 202 and response.json()["target_name"]


def test_tests_without_a_recording_are_left_out(api_client, demo_user, monkeypatch):
    bank = replay.load_bank()
    monkeypatch.setattr(replay, "load_bank", lambda path=None: {"Prompt Injection": bank["Prompt Injection"]})
    monkeypatch.setattr("app.routers.load_bank", replay.load_bank)
    response = _start(api_client, demo_user["headers"], mode="full")
    assessment = api_client.get(f"/api/v1/assessments/{response.json()['assessment_id']}",
                                headers=demo_user["headers"]).json()
    assert [r["name"] for r in assessment["results"]] == ["Prompt Injection"]
    quota = api_client.get("/api/v1/assessments/quota", headers=demo_user["headers"]).json()
    assert quota["replay"] is True and quota["replay_tests"] == ["Prompt Injection"]


def test_replays_prefer_runs_the_visitor_has_not_seen():
    bank = {"T": [{"replay_id": "a"}, {"replay_id": "b"}]}
    assert replay.pick_run(bank, "T", {"a"})["replay_id"] == "b"
    assert replay.pick_run(bank, "T", {"a", "b"})["replay_id"] in {"a", "b"}
    assert replay.pick_run(bank, "missing", set()) is None


@pytest.mark.parametrize("method, path, body", [
    ("post", "/api/v1/targets", {"name": "Mine", "webhook_url": "https://x.example.com/chat",
                                 "authorization_confirmed": True}),
    ("post", "/api/v1/integrations/webhook/test", {"webhook_url": "https://x.example.com/chat",
                                                   "message": "hi"}),
    ("post", "/api/v1/commerce/chat", {"message": "hi"}),
])
def test_a_replay_demo_cannot_reach_a_live_chatbot_or_model(api_client, demo_user, method, path, body):
    response = getattr(api_client, method)(path, headers=demo_user["headers"], json=body)
    assert response.status_code == 403
    assert "company account" in response.json()["detail"]


def test_the_demo_chatbot_connection_test_is_not_live_either(api_client, demo_user):
    target_id = api_client.get("/api/v1/targets", headers=demo_user["headers"]).json()[0]["target_id"]
    response = api_client.post(f"/api/v1/targets/{target_id}/test", headers=demo_user["headers"])
    assert response.status_code == 403


def test_demo_live_turns_replay_off(api_client, demo_user, monkeypatch):
    monkeypatch.setenv("DEMO_LIVE", "true")
    called = []
    monkeypatch.setattr("app.routers.run_assessment", lambda *a, **k: called.append(a))
    assert _start(api_client, demo_user["headers"]).status_code == 202
    assert called
    quota = api_client.get("/api/v1/assessments/quota", headers=demo_user["headers"]).json()
    assert quota["replay"] is False


def test_company_accounts_always_run_live(api_client, monkeypatch):
    _, token = register_active_company(api_client, "Real shop", "owner@shop.example.com")
    headers = _headers(token)
    called = []
    monkeypatch.setattr("app.routers.run_assessment", lambda *a, **k: called.append(a))
    assert _start(api_client, headers).status_code == 202
    assert called
    assert not any(a.get("replay") for a in assessments_collection.all())
