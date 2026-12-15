from __future__ import annotations

from fastapi import APIRouter, Request

from app.api.deps import client_ip, enforce, get_container
from app.api.schemas import SessionResponse

router = APIRouter(tags=["session"])


@router.post("/session", response_model=SessionResponse)
def create_session(request: Request) -> SessionResponse:
    """Give a website visitor a signed, expiring session token."""
    container = get_container(request)
    enforce(container, container.limits.session_create_ip_minute, client_ip(request))
    token, _claims = container.tokens.issue()
    return SessionResponse(token=token, expires_in=container.tokens.ttl_seconds)
