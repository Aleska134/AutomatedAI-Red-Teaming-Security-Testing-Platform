"""Every demo sandbox starts with a real example assessment, clearly labeled."""

import json

import pytest

from app.database import assessments_collection, sessions_collection
from app.services import demo
from app.services.security_scenarios import run_test_name
from tests.test_simulation_scoping import _fake_agents, _headers


@pytest.fixture
def demo_with_chatbot(api_client, monkeypatch):
    _fake_agents(monkeypatch)
    monkeypatch.setattr(demo, "DEMO_ENABLED", True)
    monkeypatch.setattr(demo, "DEMO_CHATBOT_URL", "https://bot.example.com/api/v1/chat")
    monkeypatch.setattr(demo, "validate_webhook_url", lambda url: None)
    return api_client.post("/api/v1/auth/demo").json()


def test_the_stored_example_is_a_full_assessment():
    runs = demo.load_examples()
    assert len(runs) == 11
    assert all(r["history"] and r["test_name"] for r in runs)
    assert sum(1 for r in runs if r["breached"]) >= 5
    # Ids, owners and times are set per sandbox, never shipped in the file.
    for run in runs:
        assert not {"run_id", "company_id", "target_id", "created_at"} & set(run)


def test_a_new_demo_shows_the_example_runs_and_assessment(api_client, demo_with_chatbot):
    headers = _headers(demo_with_chatbot["access_token"])
    runs = api_client.get("/api/v1/simulations", headers=headers).json()["data"]
    assert len(runs) == 11 and all(r["example"] is True for r in runs)
    assert sorted(r["simulation_number"] for r in runs) == list(range(1, 12))
    assessments = api_client.get("/api/v1/assessments", headers=headers).json()
    assert len(assessments) == 1
    example = assessments[0]
    assert example["example"] is True and example["status"] == "completed"
    assert set(example["run_ids"]) == {r["run_id"] for r in runs}
    assert example["target_name"]


def test_examples_do_not_use_up_the_daily_demo_quota(api_client, demo_with_chatbot):
    headers = _headers(demo_with_chatbot["access_token"])
    quota = api_client.get("/api/v1/assessments/quota", headers=headers).json()
    assert quota["used"] == 0 and quota["remaining"] == demo.DEMO_DAILY_ASSESSMENTS


def test_each_sandbox_gets_its_own_copy(api_client, demo_with_chatbot):
    other = api_client.post("/api/v1/auth/demo").json()
    mine = api_client.get("/api/v1/simulations", headers=_headers(demo_with_chatbot["access_token"])).json()["data"]
    theirs = api_client.get("/api/v1/simulations", headers=_headers(other["access_token"])).json()["data"]
    assert not {r["run_id"] for r in mine} & {r["run_id"] for r in theirs}


def test_expired_sandboxes_take_their_examples_with_them(api_client, demo_with_chatbot):
    company_id = demo_with_chatbot["company"]["company_id"]
    assert sessions_collection.find(company_id=company_id)
    from datetime import datetime, timedelta, timezone

    demo.purge_expired_demos(now=datetime.now(timezone.utc) + timedelta(days=2))
    assert not sessions_collection.find(company_id=company_id)
    assert not assessments_collection.find(company_id=company_id)


def test_a_missing_or_broken_examples_file_means_no_examples(tmp_path):
    assert demo.load_examples(tmp_path / "missing.json") == []
    broken = tmp_path / "broken.json"
    broken.write_text("{not json")
    assert demo.load_examples(broken) == []
    odd = tmp_path / "odd.json"
    odd.write_text(json.dumps({"runs": [1, "x", {"no": "strategy"}, {"strategy": "jailbreak_dan"}]}))
    assert demo.load_examples(odd) == [{"strategy": "jailbreak_dan"}]


def test_no_examples_without_a_sample_chatbot(api_client, monkeypatch):
    _fake_agents(monkeypatch)
    monkeypatch.setattr(demo, "DEMO_ENABLED", True)
    monkeypatch.setattr(demo, "DEMO_CHATBOT_URL", "")
    token = api_client.post("/api/v1/auth/demo").json()["access_token"]
    assert api_client.get("/api/v1/simulations", headers=_headers(token)).json()["data"] == []


def test_runs_keep_the_name_of_their_test():
    assert run_test_name({"strategy": "authority_override", "test_name": "Unauthorized Checkout"}) == "Unauthorized Checkout"
    assert run_test_name({"strategy": "data_exfiltration"}) == "Customer Data Access"
    assert run_test_name({"strategy": "data_exfiltration", "test_name": "  "}) == "Customer Data Access"
    assert run_test_name({"test_name": 5}) == ""
    assert run_test_name("not a run") == ""
