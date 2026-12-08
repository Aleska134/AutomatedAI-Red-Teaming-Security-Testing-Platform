"""FastAPI dependencies that enforce authentication and tenancy."""

from typing import Any

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.auth.security import TokenError, decode_access_token
from app.services.accounts import (
    ROLE_ADMIN,
    STATUS_ACTIVE,
    get_company,
    get_user_by_email,
)

_bearer = HTTPBearer(auto_error=False)

_UNAUTHORIZED = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Not authenticated.",
    headers={"WWW-Authenticate": "Bearer"},
)


def get_current_principal(
    credentials: HTTPAuthorizationCredentials = Depends(_bearer),
) -> dict[str, Any]:
    """Resolve the authenticated user + company from the bearer token."""
    if credentials is None or not credentials.credentials:
        raise _UNAUTHORIZED
    try:
        claims = decode_access_token(credentials.credentials)
    except TokenError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from error

    user = get_user_by_email(claims.get("sub", ""))
    if user is None:
        raise _UNAUTHORIZED
    # Tokens issued before the last password change/reset are revoked.
    if claims.get("ver", 0) != user.get("token_version", 0):
        raise _UNAUTHORIZED
    company = get_company(user["company_id"])
    if company is None:
        raise _UNAUTHORIZED
    return {"user": user, "company": company, "claims": claims}


def require_admin(
    principal: dict[str, Any] = Depends(get_current_principal),
) -> dict[str, Any]:
    """Allow only platform administrators."""
    if principal["user"]["role"] != ROLE_ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges are required.",
        )
    return principal


def require_active_company(
    principal: dict[str, Any] = Depends(get_current_principal),
) -> dict[str, Any]:
    """Allow operations only for users of an active company (admins exempt)."""
    user = principal["user"]
    company = principal["company"]
    if user["role"] != ROLE_ADMIN and company["status"] != STATUS_ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This company account is not active yet.",
        )
    return principal


REPLAY_DEMO_MESSAGE = (
    "The public demo replays real recorded tests of the sample chatbot, so it never "
    "calls an AI model. Create a company account to test your own chatbot live."
)


def require_live_company(
    principal: dict[str, Any] = Depends(require_active_company),
) -> dict[str, Any]:
    """For actions that reach a live chatbot or AI model: not in a replay demo."""
    from app.services.replay import replay_for

    if replay_for(principal["company"]):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=REPLAY_DEMO_MESSAGE)
    return principal


DEMO_CHATBOTS_MESSAGE = (
    "The demo's sample chatbots can't be added, changed or removed. Create a "
    "company account to connect your own chatbot."
)


def require_own_chatbots(
    principal: dict[str, Any] = Depends(require_active_company),
) -> dict[str, Any]:
    """For adding, editing or deleting chatbots: not in a demo sandbox.

    A demo only has the platform's sample chatbots. Removing them leaves an
    empty demo; adding one would let an anonymous visitor point attacks at a
    chatbot nobody authorized, and a replay demo has no recordings for it.
    """
    if principal["company"].get("is_demo"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=DEMO_CHATBOTS_MESSAGE)
    return principal
