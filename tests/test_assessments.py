"""Background assessments: run on the server, report progress, notify at the end."""

from app.database import assessments_collection
from app.services import assessments, notify
from tests.conftest import register_active_company
from tests.test_simulation_scoping import _fake_agents, _headers


def test_a_quick_assessment_runs_every_test_in_the_background(api_client, monkeypatch):
    _fake_agents(monkeypatch)
    _, token = register_active_company(api_client, "Shop", "shop@assess.test")

    started = api_client.post("/api/v1/assessments", headers=_headers(token),
                              json={"mode": "quick", "turns": 1})
    assert started.status_code == 202
    assessment_id = started.json()["assessment_id"]

    # TestClient runs background tasks before returning, so it is finished now.
    view = api_client.get(f"/api/v1/assessments/{assessment_id}", headers=_headers(token)).json()
    assert view["status"] == "completed"
    assert view["total"] == view["done"] == 3
    assert [r["outcome"] for r in view["results"]] == ["SECURED"] * 3
    assert len(view["run_ids"]) == 3
    for run_id in view["run_ids"]:
        run = api_client.get(f"/api/v1/test-runs/{run_id}", headers=_headers(token))
        assert run.status_code == 200


def test_assessments_are_private_to_their_company(api_client, monkeypatch):
    _fake_agents(monkeypatch)
    _, a = register_active_company(api_client, "A", "a@assess.test")
    _, b = register_active_company(api_client, "B", "b@assess.test")
    assessment_id = api_client.post("/api/v1/assessments", headers=_headers(a),
                                    json={"mode": "quick", "turns": 1}).json()["assessment_id"]

    assert api_client.get(f"/api/v1/assessments/{assessment_id}", headers=_headers(b)).status_code == 404
    assert api_client.get("/api/v1/assessments", headers=_headers(b)).json() == []


def test_only_one_assessment_runs_at_a_time(api_client, monkeypatch):
    _, token = register_active_company(api_client, "Shop", "shop@assess.test")
    monkeypatch.setattr("app.routers.run_assessment", lambda *a, **k: None)  # stays queued

    first = api_client.post("/api/v1/assessments", headers=_headers(token), json={"mode": "quick"})
    second = api_client.post("/api/v1/assessments", headers=_headers(token), json={"mode": "quick"})

    assert first.status_code == 202 and second.status_code == 409


def test_restart_marks_unfinished_assessments_interrupted(api_client):
    assessments_collection.insert({"assessment_id": "a-1", "company_id": "c", "status": "running",
                                   "created_at": "2026-01-01"})
    assert assessments.mark_interrupted() == 1
    assert assessments_collection.get(assessment_id="a-1")["status"] == "interrupted"


def test_finishing_sends_one_email_with_counts_only(api_client, monkeypatch):
    _fake_agents(monkeypatch)
    sent = []
    monkeypatch.setattr(notify, "send_email", lambda to, subject, body: sent.append((to, subject, body)) or True)
    _, token = register_active_company(api_client, "Shop", "owner@assess.test")

    api_client.post("/api/v1/assessments", headers=_headers(token), json={"mode": "quick", "turns": 1})

    assert len(sent) == 1
    to, subject, body = sent[0]
    assert to == "owner@assess.test"
    assert "blocked all 3 attacks" in subject
    assert "hi" not in body.split()  # no transcript content


def test_email_is_skipped_without_smtp_or_for_demo_addresses(monkeypatch):
    monkeypatch.delenv("SMTP_HOST", raising=False)
    assert notify.send_email("someone@example.com", "s", "b") is False
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    assert notify.send_email("demo-1234@demo.invalid", "s", "b") is False


def test_an_empty_selection_is_rejected(api_client):
    _, token = register_active_company(api_client, "Shop", "shop@assess.test")
    response = api_client.post("/api/v1/assessments", headers=_headers(token),
                               json={"mode": "pick", "chosen_names": []})
    assert response.status_code == 400
