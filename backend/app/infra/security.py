"""Signed, stateless session tokens for anonymous website visitors.

Token format:  v1.<session_id>.<expires_at>.<signature>
The signature is HMAC-SHA256 over the first three parts, so a token cannot be
forged or extended without SESSION_SECRET. Nothing about the visitor is stored.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass

_VERSION = "v1"


@dataclass(frozen=True)
class SessionClaims:
    session_id: str
    expires_at: int


def constant_time_equals(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def short_hash(value: str, length: int = 10) -> str:
    """A stable, non-reversible label for logs (never log raw session ids or IPs)."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:length]


class SessionTokens:
    def __init__(
        self,
        secret: str,
        ttl_seconds: int = 12 * 3600,
        clock: Callable[[], float] = time.time,
    ):
        if len(secret) < 16:
            raise ValueError("SESSION_SECRET must be at least 16 characters")
        self._key = secret.encode("utf-8")
        self._ttl = ttl_seconds
        self._clock = clock

    @property
    def ttl_seconds(self) -> int:
        return self._ttl

    def _sign(self, payload: str) -> str:
        digest = hmac.new(self._key, payload.encode("utf-8"), hashlib.sha256).digest()
        return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")

    def issue(self) -> tuple[str, SessionClaims]:
        claims = SessionClaims(
            session_id=secrets.token_urlsafe(16),
            expires_at=int(self._clock()) + self._ttl,
        )
        payload = f"{_VERSION}.{claims.session_id}.{claims.expires_at}"
        return f"{payload}.{self._sign(payload)}", claims

    def verify(self, token: str | None) -> SessionClaims | None:
        """Return the claims for a valid, unexpired token, otherwise None."""
        if not token or len(token) > 256:
            return None
        parts = token.split(".")
        if len(parts) != 4 or parts[0] != _VERSION:
            return None
        version, session_id, expires_raw, signature = parts
        payload = f"{version}.{session_id}.{expires_raw}"
        if not constant_time_equals(signature, self._sign(payload)):
            return None
        try:
            expires_at = int(expires_raw)
        except ValueError:
            return None
        if expires_at <= int(self._clock()):
            return None
        return SessionClaims(session_id=session_id, expires_at=expires_at)
