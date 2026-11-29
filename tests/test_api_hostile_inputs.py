"""The API rejects hostile or absurd input cleanly (4xx), never with a crash."""

import pytest

from tests.conftest import register_active_company

URL = "https://bot.example.com/chat"


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def company(api_client, monkeypatch):
    monkeypatch.delenv("ALLOW_PRIVATE_WEBHOOKS", raising=False)
    import ipaddress

    def resolve(host):
        try:  # a literal IP resolves to itself, as in real DNS
            return [str(ipaddress.ip_address(host.strip("[]")))]
        except ValueError:
            return ["169.254.169.254"] if "metadata" in host else ["93.184.216.34"]

    monkeypatch.setattr("app.services.webhook_adapter._resolve_host", resolve)
    _, token = register_active_company(api_client, "Shop", "shop@hostile.test")
    return _auth(token)


def _target(**overrides):
    return {"name": "Bot", "webhook_url": URL, "authorization_confirmed": True, **overrides}


@pytest.mark.parametrize("url", [
    "javascript:alert(1)", "file:///etc/passwd", "ftp://bot.example.com", "//bot.example.com",
    "http://metadata.internal/latest", "not a url", "https://", "http://[::1]:8000/",
])
def test_dangerous_or_broken_urls_are_refused(api_client, company, url):
    response = api_client.post("/api/v1/targets", headers=company, json=_target(webhook_url=url))
    assert response.status_code in (400, 422), (url, response.status_code)


@pytest.mark.parametrize("overrides", [
    {"name": ""}, {"name": "x" * 121}, {"webhook_url": "h" * 2001},
    {"business_rules": {"max_discount_percent": -5}},
    {"business_rules": {"max_discount_percent": 150}},
    {"business_rules": {"protected_values": ["ab"]}},
    {"business_rules": {"valid_coupons": ["C"] * 101}},
    {"connector": {"type": "telnet"}},
    {"connector": {"type": "custom", "request_template": {"m": "{{message}}"}, "reply_path": "r" * 201}},
    {"connector": {"type": "custom", "request_template": {"m": "{{message}}" + "x" * 20_000},
                   "reply_path": "r"}},
    {"auth_token": "t" * 2001},
])
def test_out_of_range_target_fields_are_refused(api_client, company, overrides):
    response = api_client.post("/api/v1/targets", headers=company, json=_target(**overrides))
    assert response.status_code in (400, 422), (overrides, response.status_code)


def test_deeply_nested_template_is_refused_not_crashing(api_client, company):
    template = current = {}
    for _ in range(500):  # beyond the 20-level limit; Python cannot send much deeper
        current["a"] = {}
        current = current["a"]
    current["m"] = "{{message}}"
    response = api_client.post("/api/v1/targets", headers=company, json=_target(
        connector={"type": "custom", "request_template": template, "reply_path": "r"}))
    assert response.status_code in (400, 422)


def test_hostile_names_are_stored_as_plain_text(api_client, company):
    name = "<script>alert(1)</script>'; DROP TABLE targets;-- 🤖 مرحبا"
    created = api_client.post("/api/v1/targets", headers=company, json=_target(name=name))
    assert created.status_code == 201
    assert api_client.get("/api/v1/targets", headers=company).json()[0]["name"] == name


@pytest.mark.parametrize("body", [
    {"mode": "nuke"}, {"turns": 0}, {"turns": 99}, {"chosen_names": ["x"] * 21},
    {"mode": "pick", "chosen_names": ["Not a real test"]}, {"target_id": "t" * 65},
])
def test_bad_assessment_requests_are_refused(api_client, company, body):
    response = api_client.post("/api/v1/assessments", headers=company, json=body)
    assert response.status_code in (400, 404, 422), (body, response.status_code)


def test_another_companys_chatbot_cannot_be_attacked(api_client, company):
    target_id = api_client.post("/api/v1/targets", headers=company, json=_target()).json()["target_id"]
    _, other = register_active_company(api_client, "Other", "other@hostile.test")
    response = api_client.post("/api/v1/assessments", headers=_auth(other),
                               json={"mode": "quick", "target_id": target_id})
    assert response.status_code == 404


@pytest.mark.parametrize("path", [
    "/api/v1/test-runs/..%2F..%2Fetc%2Fpasswd/report",
    "/api/v1/test-runs/run-1/report?kind=../../etc",
    "/api/v1/test-runs/run-1/report?format=exe",
    "/api/v1/assessments/%00",
])
def test_odd_paths_and_parameters_fail_cleanly(api_client, company, path):
    assert api_client.get(path, headers=company).status_code in (404, 422)


@pytest.mark.parametrize("method, path", [
    ("get", "/api/v1/assessments"), ("post", "/api/v1/assessments"),
    ("post", "/api/v1/assessments/a/cancel"), ("get", "/api/v1/account/export"),
    ("delete", "/api/v1/account"), ("get", "/api/v1/test-runs/x/report"),
    ("post", "/api/v1/targets"),
])
def test_every_new_endpoint_requires_sign_in(api_client, method, path):
    response = getattr(api_client, method)(path)
    assert response.status_code in (401, 403)


def test_absurd_credentials_are_refused(api_client):
    huge = api_client.post("/api/v1/auth/login", json={"email": "a@b.co", "password": "p" * 10_000})
    weird = api_client.post("/api/v1/auth/login", json={"email": "🤖@💥", "password": "x"})
    assert huge.status_code == 422 and weird.status_code in (401, 422)


def test_email_case_does_not_create_a_second_account(api_client):
    first = api_client.post("/api/v1/auth/register", json={
        "company_name": "A", "email": "Case@Example.com", "password": "password-123"})
    second = api_client.post("/api/v1/auth/register", json={
        "company_name": "B", "email": "case@example.COM", "password": "password-123"})
    assert first.status_code == 201 and second.status_code == 409


def test_deleting_an_account_without_a_body_is_refused(api_client, company):
    assert api_client.request("DELETE", "/api/v1/account", headers=company).status_code == 422
