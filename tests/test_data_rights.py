"""Companies can download all their data and erase their account."""

from app.database import sessions_collection, targets_collection
from tests.conftest import register_active_company


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def _company_with_data(api_client, email):
    company_id, token = register_active_company(api_client, "Shop", email, "company-pass-1")
    targets_collection.insert({"target_id": f"t-{email}", "company_id": company_id, "name": "Bot",
                               "webhook_url": "https://bot.example.com", "auth_token_encrypted": "SECRET",
                               "created_at": "2026-01-01"})
    sessions_collection.insert({"run_id": f"r-{email}", "company_id": company_id})
    return company_id, token


def test_export_contains_the_companys_data_but_no_secrets(api_client):
    _, token = _company_with_data(api_client, "a@rights.test")
    _company_with_data(api_client, "b@rights.test")

    data = api_client.get("/api/v1/account/export", headers=_auth(token)).json()

    assert [u["email"] for u in data["users"]] == ["a@rights.test"]
    assert [t["target_id"] for t in data["chatbots"]] == ["t-a@rights.test"]
    assert [r["run_id"] for r in data["test_runs"]] == ["r-a@rights.test"]
    text = str(data)
    assert "password_hash" not in text and "SECRET" not in text


def test_deleting_an_account_erases_only_that_company(api_client):
    company_id, token = _company_with_data(api_client, "a@rights.test")
    other_id, _ = _company_with_data(api_client, "b@rights.test")

    wrong = api_client.request("DELETE", "/api/v1/account", headers=_auth(token),
                               json={"password": "nope", "confirm": "DELETE"})
    done = api_client.request("DELETE", "/api/v1/account", headers=_auth(token),
                              json={"password": "company-pass-1", "confirm": "DELETE"})

    assert wrong.status_code == 400 and done.status_code == 200
    assert targets_collection.find(company_id=company_id) == []
    assert sessions_collection.find(company_id=company_id) == []
    assert targets_collection.find(company_id=other_id)
    assert api_client.get("/api/v1/account/export", headers=_auth(token)).status_code == 401


def test_deletion_needs_the_word_delete(api_client):
    _, token = _company_with_data(api_client, "a@rights.test")
    response = api_client.request("DELETE", "/api/v1/account", headers=_auth(token),
                                  json={"password": "company-pass-1", "confirm": "yes"})
    assert response.status_code == 422


def test_the_platform_admin_cannot_erase_itself(api_client, admin_token):
    response = api_client.request("DELETE", "/api/v1/account", headers=_auth(admin_token),
                                  json={"password": "x", "confirm": "DELETE"})
    assert response.status_code == 400
