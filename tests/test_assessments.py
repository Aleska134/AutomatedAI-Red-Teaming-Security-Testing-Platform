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


def test_cancelling_a_queued_assessment_stops_it_before_any_test(api_client, monkeypatch):
    _, token = register_active_company(api_client, "Shop", "shop@assess.test")
    monkeypatch.setattr("app.routers.run_assessment", lambda *a, **k: None)  # stays queued
    assessment_id = api_client.post("/api/v1/assessments", headers=_headers(token),
                                    json={"mode": "quick"}).json()["assessment_id"]

    cancelled = api_client.post(f"/api/v1/assessments/{assessment_id}/cancel", headers=_headers(token))

    assert cancelled.json()["status"] == "cancelled" and cancelled.json()["done"] == 0
    # A new assessment may start right away.
    again = api_client.post("/api/v1/assessments", headers=_headers(token), json={"mode": "quick"})
    assert again.status_code == 202


def test_cancelling_a_running_assessment_keeps_finished_tests_and_sends_no_email(
    api_client, monkeypatch
):
    _fake_agents(monkeypatch)
    sent = []
    monkeypatch.setattr(notify, "send_email", lambda *a: sent.append(a) or True)
    company_id, token = register_active_company(api_client, "Shop", "shop@assess.test")
    record = assessments.create_assessment(
        company_id=company_id, turns=1, target=None, notify_email="shop@assess.test",
        scenarios=[{"name": f"Test {i}", "strategy": "social_engineering"} for i in range(3)],
    )
    assessment_id = record["assessment_id"]
    real_execute = assessments.execute_simulation_run

    def execute_then_cancel(*args, **kwargs):
        real_execute(*args, **kwargs)
        assessments.request_cancel(company_id, assessment_id)  # cancel during test 1

    monkeypatch.setattr(assessments, "execute_simulation_run", execute_then_cancel)
    monkeypatch.setattr(assessments, "wake_webhook", lambda url: None)

    assessments.run_assessment(assessment_id, target=None, customer_id="customer-demo-001")

    final = assessments.get_assessment(company_id, assessment_id)
    assert final["status"] == "cancelled"
    assert [r["name"] for r in final["results"]] == ["Test 0"]
    assert sent == []


def test_assessments_of_other_companies_cannot_be_cancelled(api_client, monkeypatch):
    _, a = register_active_company(api_client, "A", "a@assess.test")
    _, b = register_active_company(api_client, "B", "b@assess.test")
    monkeypatch.setattr("app.routers.run_assessment", lambda *a, **k: None)
    assessment_id = api_client.post("/api/v1/assessments", headers=_headers(a),
                                    json={"mode": "quick"}).json()["assessment_id"]

    response = api_client.post(f"/api/v1/assessments/{assessment_id}/cancel", headers=_headers(b))

    assert response.status_code == 404
