"""One-click demo sandboxes: active at once, isolated per visitor, and expiring."""

from datetime import datetime, timedelta, timezone

import pytest

from app.database import companies_collection, sessions_collection, targets_collection
from app.services import demo

SAMPLE_URL = "https://sample-bot.example.test/api/v1/chat"


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def demo_on(monkeypatch):
    monkeypatch.setattr(demo, "DEMO_ENABLED", True)
    monkeypatch.setattr(demo, "DEMO_CHATBOT_URL", SAMPLE_URL)
    monkeypatch.setattr(demo, "DEMO_CHATBOT_TOKEN", "sample-token")


def test_demo_is_off_unless_enabled(api_client, monkeypatch):
    monkeypatch.setattr(demo, "DEMO_ENABLED", False)

    assert api_client.get("/api/v1/auth/demo").json()["enabled"] is False
    assert api_client.post("/api/v1/auth/demo").status_code == 404


def test_demo_status_reports_sample_chatbot(api_client, demo_on):
    assert api_client.get("/api/v1/auth/demo").json() == {
        "enabled": True,
        "has_sample_chatbot": True,
    }


def test_demo_sandbox_is_active_and_has_the_sample_chatbot(api_client, demo_on):
    response = api_client.post("/api/v1/auth/demo")

    assert response.status_code == 201
    body = response.json()
    assert body["company"]["status"] == "active"
    assert body["company"]["is_demo"] is True
    assert body["company"]["demo_expires_at"]
    targets = api_client.get("/api/v1/targets", headers=_auth(body["access_token"])).json()
    assert [t["webhook_url"] for t in targets] == [SAMPLE_URL]
    assert targets[0]["authorization_confirmed_at"]
    assert targets[0]["business_rules"]["valid_coupons"] == ["TECH10"]


def test_demo_works_without_a_sample_chatbot(api_client, demo_on, monkeypatch):
    monkeypatch.setattr(demo, "DEMO_CHATBOT_URL", "")

    token = api_client.post("/api/v1/auth/demo").json()["access_token"]

    assert api_client.get("/api/v1/targets", headers=_auth(token)).json() == []


def test_each_visitor_gets_their_own_sandbox(api_client, demo_on):
    first = api_client.post("/api/v1/auth/demo").json()
    second = api_client.post("/api/v1/auth/demo").json()

    assert first["company"]["company_id"] != second["company"]["company_id"]
    first_targets = api_client.get("/api/v1/targets", headers=_auth(first["access_token"]))
    second_targets = api_client.get("/api/v1/targets", headers=_auth(second["access_token"]))
    assert {t["target_id"] for t in first_targets.json()}.isdisjoint(
        t["target_id"] for t in second_targets.json()
    )


def test_demo_sandboxes_are_hidden_from_the_admin_list(api_client, admin_token, demo_on):
    api_client.post("/api/v1/auth/demo")

    companies = api_client.get("/api/v1/admin/companies", headers=_auth(admin_token)).json()

    assert companies and not any(c["is_demo"] for c in companies)


def test_expired_sandboxes_are_purged_with_their_data(api_client, admin_token, demo_on):
    company_id = api_client.post("/api/v1/auth/demo").json()["company"]["company_id"]
    sessions_collection.insert({"run_id": "run-demo", "company_id": company_id})

    later = datetime.now(timezone.utc) + timedelta(hours=demo.DEMO_TTL_HOURS + 1)
    assert demo.purge_expired_demos(now=later) == 1

    assert companies_collection.find(company_id=company_id) == []
    assert targets_collection.find(company_id=company_id) == []
    assert sessions_collection.find(company_id=company_id) == []
    # Real companies (the admin's) are never purged.
    assert any(not c.get("is_demo") for c in companies_collection.all())


def test_fresh_sandboxes_survive_a_purge(api_client, demo_on):
    company_id = api_client.post("/api/v1/auth/demo").json()["company"]["company_id"]

    assert demo.purge_expired_demos() == 0
    assert companies_collection.find(company_id=company_id)


def test_demo_password_cannot_be_guessed(api_client, demo_on):
    email = demo.create_demo_company()

    login = api_client.post("/api/v1/auth/login", json={"email": email, "password": "password"})

    assert login.status_code == 401
