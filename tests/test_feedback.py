"""Voluntary feedback: anyone signed in can send it; only the admin reads it."""

import pytest

from app.database import feedback_collection
from app.services import demo, feedback
from tests.conftest import register_active_company
from tests.test_simulation_scoping import _headers


@pytest.fixture
def company(api_client):
    company_id, token = register_active_company(api_client, "Shop", "owner@shop.example.com")
    return company_id, _headers(token)


@pytest.fixture
def emails(monkeypatch):
    sent = []
    monkeypatch.setattr(feedback, "ADMIN_EMAIL", "me@example.com")
    monkeypatch.setattr(feedback.notify, "send_email",
                        lambda to, subject, body: sent.append((to, subject, body)) or True)
    return sent


def _send(api_client, headers, **body):
    return api_client.post("/api/v1/feedback", headers=headers, json=body)


def test_a_company_sends_feedback_and_the_admin_is_emailed(api_client, company, emails):
    _, headers = company
    response = _send(api_client, headers, rating=4, message="Clear report!",
                     contact_email="owner@shop.example.com")
    assert response.status_code == 201
    body = response.json()
    assert body["rating"] == 4 and body["company_name"] == "Shop" and not body["is_demo"]
    (to, subject, text), = emails
    assert to == "me@example.com" and "4/5" in subject and "Clear report!" in text
    assert "owner@shop.example.com" in text


def test_a_rating_or_a_message_is_enough_but_not_neither(api_client, company, emails):
    _, headers = company
    assert _send(api_client, headers, rating=5).status_code == 201
    assert _send(api_client, headers, message="Nice").status_code == 201
    empty = _send(api_client, headers, message="   ")
    assert empty.status_code == 400 and "rating or a message" in empty.json()["detail"]
    assert _send(api_client, headers, rating=6).status_code == 422


def test_no_email_is_kept_unless_the_person_adds_one(api_client, company, emails):
    _, headers = company
    assert _send(api_client, headers, rating=3).json()["contact_email"] is None
    assert _send(api_client, headers, rating=3, contact_email="nope").status_code == 400


def test_each_company_can_send_a_few_per_hour(api_client, company, emails):
    _, headers = company
    for _ in range(feedback.HOURLY_LIMIT):
        assert _send(api_client, headers, rating=5).status_code == 201
    assert _send(api_client, headers, rating=5).status_code == 400


def test_demo_visitors_can_send_feedback_and_it_outlives_the_sandbox(api_client, monkeypatch, emails):
    monkeypatch.setattr(demo, "DEMO_ENABLED", True)
    monkeypatch.setattr(demo, "DEMO_CHATBOT_URL", "")
    token = api_client.post("/api/v1/auth/demo").json()["access_token"]
    assert _send(api_client, _headers(token), rating=5).json()["is_demo"] is True
    assert "demo visitor" in emails[0][1]
    from datetime import datetime, timedelta, timezone
    demo.purge_expired_demos(now=datetime.now(timezone.utc) + timedelta(days=2))
    assert len(feedback_collection.all()) == 1


def test_only_the_admin_reads_feedback(api_client, company, admin_token, emails):
    _, headers = company
    _send(api_client, headers, rating=2, message="Confusing at first")
    assert api_client.get("/api/v1/admin/feedback", headers=headers).status_code == 403
    listed = api_client.get("/api/v1/admin/feedback", headers=_headers(admin_token)).json()
    assert [f["message"] for f in listed] == ["Confusing at first"]


def test_account_export_and_deletion_cover_feedback(api_client, company, emails):
    company_id, headers = company
    _send(api_client, headers, rating=4, message="Good")
    exported = api_client.get("/api/v1/account/export", headers=headers).json()
    assert [f["message"] for f in exported["feedback"]] == ["Good"]
    from app.services.accounts import delete_company_data
    delete_company_data(company_id)
    assert feedback_collection.find(company_id=company_id) == []
