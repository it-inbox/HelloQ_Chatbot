"""Exact-match cache for repeated first-turn questions (FAQ traffic).

Re-ingesting content calls ``bump_version()`` so stale answers are never served.
Set ANSWER_CACHE_TTL_SECONDS=0 to disable.
"""

from __future__ import annotations

import hashlib
import json
import time
from typing import Any

from app.infra.kv import KeyValueStore

_VERSION_KEY = "cache:version"
_TEN_YEARS = 10 * 365 * 86400


class AnswerCache:
    def __init__(self, store: KeyValueStore, ttl_seconds: int = 3600):
        self._store = store
        self._ttl = ttl_seconds

    @property
    def enabled(self) -> bool:
        return self._ttl > 0

    def _key(self, question: str) -> str:
        version = self._store.get(_VERSION_KEY) or "0"
        normalized = " ".join(question.lower().split())
        digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:32]
        return f"cache:answer:{version}:{digest}"

    def get(self, question: str) -> dict[str, Any] | None:
        if not self.enabled:
            return None
        raw = self._store.get(self._key(question))
        if not raw:
            return None
        try:
            value = json.loads(raw)
        except ValueError:
            return None
        return value if isinstance(value, dict) else None

    def put(self, question: str, payload: dict[str, Any]) -> None:
        if self.enabled:
            self._store.set(self._key(question), json.dumps(payload), self._ttl)

    def bump_version(self) -> None:
        self._store.set(_VERSION_KEY, str(time.time_ns()), _TEN_YEARS)
