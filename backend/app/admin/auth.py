"""Admin sign-in for the dashboard: one admin account configured by environment variables.

- The password is never stored, only a salted PBKDF2 hash (ADMIN_PASSWORD_HASH).
  Create it with:  python -m scripts.hash_password
- A successful login returns a signed, expiring token ``a1.<expires_at>.<signature>``.
  It uses a key derived from SESSION_SECRET that differs from the visitor-token key, so a
  visitor token can never be used as an admin token (and the reverse).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time
from collections.abc import Callable

from app.infra.security import constant_time_equals

_SCHEME = "pbkdf2_sha256"
DEFAULT_ITERATIONS = 310_000
_VERSION = "a1"


def hash_password(password: str, iterations: int = DEFAULT_ITERATIONS) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return "$".join(
        [
            _SCHEME,
            str(iterations),
            base64.b64encode(salt).decode("ascii"),
            base64.b64encode(digest).decode("ascii"),
        ]
    )


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, iterations_raw, salt_b64, digest_b64 = stored.split("$")
        if scheme != _SCHEME:
            return False
        iterations = int(iterations_raw)
        if not 1 <= iterations <= 5_000_000:
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(digest_b64)
    except (ValueError, TypeError):
        return False
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(actual, expected)


class AdminAuth:
    """Checks the admin credentials and issues/verifies admin tokens."""

    def __init__(
        self,
        username: str,
        password_hash: str,
        secret: str,
        ttl_seconds: int = 8 * 3600,
        clock: Callable[[], float] = time.time,
    ):
        self._username = username
        self._password_hash = password_hash
        self._key = hashlib.sha256(b"helloq-admin|" + secret.encode("utf-8")).digest()
        self._ttl = ttl_seconds
        self._clock = clock

    @property
    def ttl_seconds(self) -> int:
        return self._ttl

    def check_credentials(self, username: str, password: str) -> bool:
        # Always run the (slow) password check so timing does not reveal a valid username.
        password_ok = verify_password(password, self._password_hash)
        username_ok = constant_time_equals(username, self._username)
        return password_ok and username_ok

    def _sign(self, payload: str) -> str:
        digest = hmac.new(self._key, payload.encode("utf-8"), hashlib.sha256).digest()
        return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")

    def issue(self) -> str:
        payload = f"{_VERSION}.{int(self._clock()) + self._ttl}"
        return f"{payload}.{self._sign(payload)}"

    def verify(self, token: str | None) -> bool:
        if not token or len(token) > 128:
            return False
        parts = token.split(".")
        if len(parts) != 3 or parts[0] != _VERSION:
            return False
        payload = f"{parts[0]}.{parts[1]}"
        if not constant_time_equals(parts[2], self._sign(payload)):
            return False
        try:
            return int(parts[1]) > int(self._clock())
        except ValueError:
            return False
