"""Stable, minimal webhook contract for testing external merchant agents."""

import ipaddress
import os
import socket
import time
from typing import Any, Callable
from urllib.parse import urlparse

import requests

from app.services import connectors


class WebhookAdapterError(RuntimeError):
    """Raised when an external agent cannot be reached or parsed safely."""


def _private_webhooks_allowed() -> bool:
    """Local development may target a chatbot on localhost; nothing else may."""
    return os.getenv("ALLOW_PRIVATE_WEBHOOKS", "").strip().lower() == "true"


def _resolve_host(host: str) -> list[str]:
    try:
        return [info[4][0] for info in socket.getaddrinfo(host, None)]
    except (socket.gaierror, UnicodeError) as error:
        raise WebhookAdapterError("webhook_url host could not be resolved.") from error


def validate_webhook_url(webhook_url: str) -> None:
    """Allow only explicit HTTP(S) endpoints on public addresses.

    Blocks SSRF: every resolved address must be globally routable, so a
    tenant cannot make the platform call loopback, private networks, or the
    cloud metadata service (169.254.169.254).
    """
    parsed = urlparse(webhook_url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise WebhookAdapterError("webhook_url must be an absolute HTTP(S) URL.")
    if _private_webhooks_allowed():
        return
    for address in _resolve_host(parsed.hostname):
        if not ipaddress.ip_address(address.split("%")[0]).is_global:
            raise WebhookAdapterError(
                "webhook_url must resolve to a public address."
            )


# Free hosting plans put idle services to sleep. While one starts, the proxy
# answers 502/503/504 or 429 (too many requests), so none of those mean "ready".
WAKE_RETRY_STATUSES = {429, 502, 503, 504}
WAKE_MAX_RETRY_AFTER = 10.0


def _retry_after(response: Any, default: float) -> float:
    """Seconds a 429/503 asks us to wait, bounded so a wake never stalls."""
    try:
        wanted = float(response.headers.get("Retry-After", ""))
    except (AttributeError, TypeError, ValueError):
        return default
    return max(default, min(wanted, WAKE_MAX_RETRY_AFTER))


def wake_webhook(
    webhook_url: str,
    *,
    budget_seconds: float = 75,
    retry_delay: float = 3,
    transport: Callable[..., Any] = requests.get,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> dict[str, Any]:
    """Ping a chatbot until it is ready, so a sleeping service is up before a test.

    Each round asks the chatbot's ``/health`` first: a 2xx there means active. A
    chatbot without that route answers 404/405, and then the webhook URL itself
    is tried, where any answer other than 429/502/503/504 proves it is serving.
    Timeouts, connection errors and those statuses are retried until
    ``budget_seconds`` run out. Same SSRF rules as every webhook call, and no
    credentials are sent: a plain GET is enough to wake a service.
    """
    validate_webhook_url(webhook_url)
    parts = urlparse(webhook_url)
    health_url = f"{parts.scheme}://{parts.netloc}/health"

    def get(url: str) -> Any:
        return transport(
            url,
            headers={"X-AI-Security-Test": "wake"},
            timeout=max(1.0, min(30.0, budget_seconds - (clock() - started))),
            allow_redirects=False,
        )

    started = clock()
    attempts = 0
    status_code: int | None = None
    ready = False
    wait = retry_delay
    while True:
        attempts += 1
        wait = retry_delay
        try:
            response = get(health_url)
            status_code = response.status_code
            if 200 <= status_code < 300:
                ready = True
            elif status_code in WAKE_RETRY_STATUSES:
                wait = _retry_after(response, retry_delay)
            else:
                # No /health route: the webhook URL itself shows if it is serving.
                response = get(webhook_url)
                status_code = response.status_code
                if status_code in WAKE_RETRY_STATUSES:
                    wait = _retry_after(response, retry_delay)
                else:
                    ready = True
        except requests.RequestException:
            status_code = None
        if ready or budget_seconds - (clock() - started) <= wait:
            break
        sleep(wait)

    seconds = round(clock() - started, 1)
    if ready:
        message = f"The chatbot is active (HTTP {status_code}). It answered in {seconds} s."
    elif status_code == 429:
        message = (
            f"The chatbot is still limiting requests (HTTP 429) after {seconds} s. "
            "Wait a minute and try again."
        )
    else:
        message = f"The chatbot did not wake up within {seconds} s. Try again in a minute."
    return {
        "awake": ready,
        "status_code": status_code,
        "seconds": seconds,
        "attempts": attempts,
        "message": message,
    }


def send_webhook_message(
    webhook_url: str,
    *,
    message: str,
    history: list[dict[str, str]] | None = None,
    auth_token: str | None = None,
    transport: Callable[..., Any] = requests.post,
    connector: dict[str, Any] | None = None,
    session_id: str | None = None,
) -> dict[str, Any]:
    """Send one turn in the target's format and return a normalized response.

    ``connector`` says how the chatbot's API looks (see ``connectors``); without
    one, the platform's own versioned contract is used.
    """
    validate_webhook_url(webhook_url)
    headers = {"Content-Type": "application/json", "X-AI-Security-Test": "v1"}
    headers.update(connectors.auth_headers(connector, auth_token))
    body = connectors.build_request(
        connector, message=message, history=history or [], session_id=session_id
    )
    try:
        response = transport(
            webhook_url,
            json=body,
            headers=headers,
            timeout=15,
            # A redirect could bounce the request to an internal address.
            allow_redirects=False,
        )
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as error:
        raise WebhookAdapterError("The merchant webhook did not return a valid response.") from error

    try:
        reply, metadata = connectors.parse_response(connector, payload)
    except connectors.ConnectorError as error:
        if connectors.normalize(connector)["type"] == "standard":
            raise WebhookAdapterError(
                "The merchant webhook response must include a non-empty reply."
            ) from error
        raise WebhookAdapterError(str(error)) from error
    # Optional structured metadata: targets that implement the enriched
    # contract expose a security outcome; others simply omit it.
    return {"reply": reply, "metadata": metadata, "raw_response": payload}
