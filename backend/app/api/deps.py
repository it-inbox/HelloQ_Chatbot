"""Shared route helpers: container access, authentication and rate limiting."""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Header, HTTPException, Request

from app.container import Container
from app.infra.rate_limit import Limit
from app.infra.security import constant_time_equals, short_hash


@dataclass(frozen=True)
class Principal:
    session_id: str


def get_container(request: Request) -> Container:
    return request.app.state.container


def client_ip(request: Request) -> str:
    # Behind a proxy, run uvicorn with --proxy-headers and FORWARDED_ALLOW_IPS set to the
    # proxy's address so this is the real visitor address.
    return request.client.host if request.client else "unknown"


def require_ready(container: Container) -> None:
    if not container.ready:
        raise HTTPException(503, "The assistant is not available right now.")


def enforce(container: Container, limit: Limit, subject: str) -> None:
    result = container.limiter.check(subject, limit)
    if not result.allowed:
        raise HTTPException(
            429,
            "You're sending messages too quickly. Please wait a moment and try again.",
            headers={"Retry-After": str(result.retry_after)},
        )


def require_admin(request: Request, authorization: str | None = Header(default=None)) -> None:
    """Dashboard routes: needs ``Authorization: Bearer <admin token>`` from POST /api/admin/login."""
    admin = get_container(request).admin
    if admin is None:
        raise HTTPException(503, "The admin dashboard is not configured.")
    token = authorization[7:] if authorization and authorization.startswith("Bearer ") else None
    if not admin.verify(token):
        raise HTTPException(401, "Please sign in again.")


def require_principal(
    request: Request,
    x_session_token: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> Principal:
    """Accept a visitor session token, or the optional API_TOKEN as a bearer token."""
    container = get_container(request)

    claims = container.tokens.verify(x_session_token)
    if claims:
        return Principal(session_id=claims.session_id)

    api_token = container.settings.api_token
    if api_token and authorization and constant_time_equals(authorization, f"Bearer {api_token}"):
        return Principal(session_id="api-" + short_hash(client_ip(request)))

    raise HTTPException(401, "Your session has expired. Please refresh and try again.")
