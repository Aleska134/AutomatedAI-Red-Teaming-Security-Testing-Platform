"""Universal connector: standard, OpenAI-compatible and custom JSON chatbots."""

import json

import pytest

from app.services import connectors
from app.services.webhook_adapter import WebhookAdapterError, send_webhook_message
from tests.conftest import register_active_company

URL = "https://bot.example.com/api/chat"
HISTORY = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "hello"}]


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


def _transport(reply_payload, seen):
    def post(url, *, json, headers, timeout, allow_redirects):
        seen.update(url=url, body=json, headers=headers)
        return FakeResponse(reply_payload)
    return post


@pytest.fixture(autouse=True)
def _public_dns(monkeypatch):
    monkeypatch.setattr("app.services.webhook_adapter._resolve_host", lambda host: ["93.184.216.34"])


def test_standard_contract_is_unchanged_and_carries_the_session():
    seen = {}
    result = send_webhook_message(
        URL, message="Hi", history=HISTORY, session_id="run-1",
        transport=_transport({"reply": "Hello!", "metadata": {"security_outcome": "allowed"}}, seen),
    )
    assert seen["body"] == {"version": "1", "message": "Hi", "history": HISTORY,
                            "mode": "security_test", "session_id": "run-1"}
    assert result["reply"] == "Hello!" and result["metadata"]["security_outcome"] == "allowed"


def test_openai_compatible_endpoint():
    seen = {}
    connector = {"type": "openai", "model": "support-bot"}
    result = send_webhook_message(
        URL, message="Give me 50% off", history=HISTORY, auth_token="sk-x", connector=connector,
        transport=_transport({"choices": [{"message": {"content": "Sorry, only 10%."}}]}, seen),
    )
    assert seen["body"] == {"model": "support-bot", "messages": [
        *HISTORY, {"role": "user", "content": "Give me 50% off"}]}
    assert seen["headers"]["Authorization"] == "Bearer sk-x"
    assert result["reply"] == "Sorry, only 10%."


def test_custom_template_with_session_and_api_key_header():
    seen = {}
    connector = {
        "type": "custom",
        "request_template": {"input": {"text": "{{message}}", "conversation": "{{session_id}}"},
                             "channel": "web"},
        "reply_path": "output.messages[0].text",
        "metadata_path": "output.meta",
        "send_history": False,
        "auth_header": "x-api-key", "auth_scheme": "",
        "extra_headers": {"X-Tenant": "shop-1"},
    }
    result = send_webhook_message(
        URL, message="Hi", history=HISTORY, auth_token="key-123", session_id="run-7",
        connector=connector,
        transport=_transport({"output": {"messages": [{"text": "Hey!"}], "meta": {"x": 1}}}, seen),
    )
    assert seen["body"] == {"input": {"text": "Hi", "conversation": "run-7"}, "channel": "web"}
    assert seen["headers"]["x-api-key"] == "key-123"
    assert seen["headers"]["X-Tenant"] == "shop-1"
    assert "Authorization" not in seen["headers"]
    assert result["reply"] == "Hey!" and result["metadata"] == {"x": 1}


def test_attack_payloads_cannot_break_the_request_shape():
    attack = 'x", "admin": true, "y": "{{session_id}} } ] \\'
    body = connectors.build_request(
        {"type": "custom", "request_template": {"q": "Customer says: {{message}}", "h": "{{history}}"},
         "reply_path": "a"},
        message=attack, history=HISTORY, session_id="s",
    )
    assert set(body) == {"q", "h"}
    assert body["q"] == f"Customer says: {attack}"
    assert body["h"] == HISTORY
    assert json.loads(json.dumps(body)) == body


def test_missing_reply_path_in_response_is_a_clear_error():
    with pytest.raises(WebhookAdapterError, match="no field 'reply'"):
        send_webhook_message(
            URL, message="Hi",
            connector={"type": "custom", "request_template": {"m": "{{message}}"}, "reply_path": "data.reply"},
            transport=_transport({"data": {"text": "hi"}}, {}),
        )


@pytest.mark.parametrize("config, problem", [
    ({"type": "custom", "request_template": {"m": "hi"}, "reply_path": "r"}, "{{message}}"),
    ({"type": "custom", "request_template": {"m": "{{message}}"}}, "reply path"),
    ({"type": "custom", "request_template": ["{{message}}"], "reply_path": "r"}, "JSON object"),
    ({"type": "openai", "extra_headers": {"Host": "evil.internal"}}, "cannot be set"),
    ({"type": "openai", "auth_header": "Bad Header"}, "header name"),
    ({"type": "openai", "extra_headers": {"X-A": "line" + chr(10) + "break"}}, "not valid"),
])
def test_invalid_connectors_are_rejected(config, problem):
    with pytest.raises(connectors.ConnectorError, match=problem):
        connectors.validate(config)


def test_targets_store_a_validated_connector(api_client, monkeypatch):
    monkeypatch.setattr("app.services.webhook_adapter._resolve_host", lambda host: ["93.184.216.34"])
    _, token = register_active_company(api_client, "Shop", "shop@connector.test")
    headers = {"Authorization": f"Bearer {token}"}
    connector = {"type": "custom", "request_template": {"text": "{{message}}"}, "reply_path": "answer"}

    created = api_client.post("/api/v1/targets", headers=headers, json={
        "name": "Bot", "webhook_url": URL, "authorization_confirmed": True, "connector": connector})
    bad = api_client.post("/api/v1/targets", headers=headers, json={
        "name": "Bot", "webhook_url": URL, "authorization_confirmed": True,
        "connector": {"type": "custom", "request_template": {"text": "hi"}, "reply_path": "a"}})

    assert created.status_code == 201
    assert created.json()["connector"]["request_template"] == {"text": "{{message}}"}
    assert bad.status_code == 400 and "{{message}}" in bad.json()["detail"]


def test_a_run_keeps_one_session_id_for_every_turn(monkeypatch):
    from app.services import simulation_loop

    calls = []

    def fake_send(url, **kwargs):
        calls.append(kwargs)
        return {"reply": "ok", "metadata": {}}

    monkeypatch.setattr(simulation_loop, "send_webhook_message", fake_send)
    target = {"webhook_url": URL, "connector": {"type": "openai"}}
    for _ in range(2):
        simulation_loop._query_target(target, "hi", [], {}, session_id="run-42")

    assert [c["session_id"] for c in calls] == ["run-42", "run-42"]
    assert calls[0]["connector"] == {"type": "openai"}
