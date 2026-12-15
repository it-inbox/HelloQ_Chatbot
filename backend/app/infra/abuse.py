"""Temporary lock-out for sessions that keep sending attacks (prompt injection and the like)."""

from __future__ import annotations

from app.infra.kv import KeyValueStore

LOCKED_MESSAGE = (
    "Too many blocked requests from this chat. Please wait a few minutes, then ask a question about HelloQ."
)


class AbuseGuard:
    def __init__(self, store: KeyValueStore, max_strikes: int = 5, window_seconds: int = 600):
        self._store = store
        self._max = max_strikes
        self._window = window_seconds

    @staticmethod
    def _key(session_id: str) -> str:
        return f"abuse:{session_id}"

    def strike(self, session_id: str) -> int:
        """Record one blocked request and return how many this session has in the window."""
        return self._store.incr(self._key(session_id), self._window)

    def locked(self, session_id: str) -> bool:
        return int(self._store.get(self._key(session_id)) or 0) >= self._max
