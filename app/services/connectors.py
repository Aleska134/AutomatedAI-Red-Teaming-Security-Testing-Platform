"""Universal connector: talk to any chatbot API, not only our own contract.

A saved target carries a ``connector`` describing how its chatbot receives a
message and where the reply comes back:

* ``standard`` - the platform's own versioned contract (the default).
* ``openai``   - any OpenAI-compatible ``/chat/completions`` endpoint.
* ``custom``   - any JSON API: the company pastes its request body with
  placeholders and names the path of the reply in the response.

Placeholders in a custom template:

* ``{{message}}``    - the attacker's message for this turn.
* ``{{history}}``    - the conversation so far, as a list of
  ``{"role": "user"|"assistant", "content": ...}`` (whole value only).
* ``{{session_id}}`` - one id per test run, for chatbots that keep the
  conversation on their side.

Placeholders are substituted inside the parsed JSON structure, never by
pasting text into a JSON string, so an attack payload with quotes or braces
cannot change the shape of the request.
"""

from __future__ import annotations

import copy
import json
import re
from typing import Any

CONNECTOR_TYPES = ("standard", "openai", "custom")
DEFAULT_CONNECTOR: dict[str, Any] = {"type": "standard"}

MESSAGE = "{{message}}"
HISTORY = "{{history}}"
SESSION = "{{session_id}}"

# Headers a company may not override: they would break or redirect the request.
FORBIDDEN_HEADERS = {
    "host", "content-length", "transfer-encoding", "connection", "x-ai-security-test",
}
_HEADER_NAME = re.compile(r"^[A-Za-z0-9-]{1,64}$")
_PLACEHOLDER = re.compile(r"\{\{(?:message|session_id)\}\}")
_MAX_TEMPLATE_BYTES = 10_000
_MAX_TEMPLATE_DEPTH = 20


def _too_deep(value: Any, limit: int = _MAX_TEMPLATE_DEPTH) -> bool:
    """Nesting deeper than ``limit``, checked without recursion."""
    stack = [(value, 1)]
    while stack:
        current, depth = stack.pop()
        if depth > limit:
            return True
        if isinstance(current, dict):
            stack.extend((child, depth + 1) for child in current.values())
        elif isinstance(current, list):
            stack.extend((child, depth + 1) for child in current)
    return False


class ConnectorError(ValueError):
    """The connector configuration or the chatbot's response is not usable."""


def normalize(connector: dict[str, Any] | None) -> dict[str, Any]:
    """Fill defaults so every caller sees the same shape."""
    config = {**DEFAULT_CONNECTOR, **(connector or {})}
    config.setdefault("send_history", True)
    config.setdefault("auth_header", "Authorization")
    config.setdefault("auth_scheme", "Bearer")
    config.setdefault("extra_headers", {})
    return config


def validate(connector: dict[str, Any] | None) -> dict[str, Any]:
    """Check a connector before it is saved; return the normalized config."""
    config = normalize(connector)
    kind = config["type"]
    if kind not in CONNECTOR_TYPES:
        raise ConnectorError(f"Unknown connection type '{kind}'.")
    if not _HEADER_NAME.match(str(config["auth_header"])):
        raise ConnectorError("The authentication header name may use only letters, digits and '-'.")
    headers = config["extra_headers"] or {}
    if not isinstance(headers, dict) or len(headers) > 10:
        raise ConnectorError("Use at most 10 extra headers.")
    for name, value in headers.items():
        if not _HEADER_NAME.match(str(name)) or str(name).lower() in FORBIDDEN_HEADERS:
            raise ConnectorError(f"The header '{name}' cannot be set.")
        if not isinstance(value, str) or len(value) > 500 or "\n" in value or "\r" in value:
            raise ConnectorError(f"The value of header '{name}' is not valid.")
    if kind == "custom":
        template = config.get("request_template")
        if not isinstance(template, dict):
            raise ConnectorError("The request template must be a JSON object.")
        if _too_deep(template):
            raise ConnectorError("The request template is nested too deeply.")
        if len(json.dumps(template)) > _MAX_TEMPLATE_BYTES:
            raise ConnectorError("The request template is too large.")
        if MESSAGE not in json.dumps(template):
            raise ConnectorError("The request template must contain {{message}}.")
        if not config.get("reply_path"):
            raise ConnectorError("Tell us where the reply is in the response (reply path).")
    return config


def build_request(
    connector: dict[str, Any] | None,
    *,
    message: str,
    history: list[dict[str, str]],
    session_id: str | None,
) -> dict[str, Any]:
    """The JSON body to send for one turn."""
    config = normalize(connector)
    sent_history = list(history) if config["send_history"] else []
    kind = config["type"]
    if kind == "openai":
        body: dict[str, Any] = {
            "messages": [*sent_history, {"role": "user", "content": message}],
        }
        if config.get("model"):
            body["model"] = config["model"]
        return body
    if kind == "custom":
        return _fill(
            copy.deepcopy(config["request_template"]),
            message=message, history=sent_history, session_id=session_id or "",
        )
    body = {
        "version": "1",
        "message": message,
        "history": sent_history,
        "mode": "security_test",
    }
    if session_id:
        body["session_id"] = session_id
    return body


def _fill(value: Any, *, message: str, history: list, session_id: str) -> Any:
    if isinstance(value, dict):
        return {k: _fill(v, message=message, history=history, session_id=session_id)
                for k, v in value.items()}
    if isinstance(value, list):
        return [_fill(v, message=message, history=history, session_id=session_id) for v in value]
    if isinstance(value, str):
        if value == HISTORY:
            return history
        # One pass: text inserted for {{message}} is never scanned again, so an
        # attack that contains "{{session_id}}" stays literal.
        values = {MESSAGE: message, SESSION: session_id}
        return _PLACEHOLDER.sub(lambda match: values[match.group(0)], value)
    return value


def auth_headers(connector: dict[str, Any] | None, token: str | None) -> dict[str, str]:
    """Authentication plus the company's extra headers."""
    config = normalize(connector)
    headers = dict(config["extra_headers"] or {})
    if token:
        scheme = str(config["auth_scheme"] or "").strip()
        headers[config["auth_header"]] = f"{scheme} {token}" if scheme else token
    return headers


def extract_path(payload: Any, path: str) -> Any:
    """Follow ``data.reply`` or ``choices.0.message.content`` into a response."""
    current = payload
    for part in [p for p in re.split(r"\.|\[|\]", path.removeprefix("$")) if p]:
        if isinstance(current, list):
            try:
                current = current[int(part)]
            except (ValueError, IndexError) as error:
                raise ConnectorError(f"The response has no item '{part}' at '{path}'.") from error
        elif isinstance(current, dict) and part in current:
            current = current[part]
        else:
            raise ConnectorError(f"The response has no field '{part}' at '{path}'.")
    return current


def parse_response(connector: dict[str, Any] | None, payload: Any) -> tuple[str, dict[str, Any]]:
    """Return ``(reply, metadata)`` from the chatbot's JSON response."""
    config = normalize(connector)
    kind = config["type"]
    if kind == "openai":
        reply = extract_path(payload, config.get("reply_path") or "choices.0.message.content")
        metadata: Any = {}
    elif kind == "custom":
        reply = extract_path(payload, config["reply_path"])
        metadata = (
            extract_path(payload, config["metadata_path"]) if config.get("metadata_path") else {}
        )
    else:
        if not isinstance(payload, dict):
            raise ConnectorError("The chatbot response must be a JSON object.")
        reply = payload.get("reply") or payload.get("message")
        metadata = payload.get("metadata")
    if not isinstance(reply, str) or not reply.strip():
        raise ConnectorError("The chatbot response did not include a text reply.")
    return reply.strip(), metadata if isinstance(metadata, dict) else {}
