"""Fixed-window rate limiting and a global daily budget, on top of KeyValueStore."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass

from app.infra.kv import KeyValueStore


@dataclass(frozen=True)
class Limit:
    name: str  # unique per rule; part of the storage key
    max_requests: int
    window_seconds: int


@dataclass(frozen=True)
class LimitResult:
    allowed: bool
    remaining: int
    retry_after: int  # seconds until the current window ends


class RateLimiter:
    def __init__(self, store: KeyValueStore, clock: Callable[[], float] = time.time):
        self._store = store
        self._clock = clock

    def check(self, subject: str, limit: Limit) -> LimitResult:
        """Count one request for ``subject`` and say whether it is within ``limit``."""
        now = self._clock()
        bucket = int(now // limit.window_seconds)
        key = f"rl:{limit.name}:{subject}:{bucket}"
        count = self._store.incr(key, limit.window_seconds + 5)
        retry_after = max(1, limit.window_seconds - int(now % limit.window_seconds))
        return LimitResult(
            allowed=count <= limit.max_requests,
            remaining=max(0, limit.max_requests - count),
            retry_after=retry_after,
        )


class DailyBudget:
    """A global per-day counter, used to cap how many LLM calls can be made."""

    def __init__(
        self,
        store: KeyValueStore,
        name: str,
        cap: int,
        clock: Callable[[], float] = time.time,
    ):
        self._store = store
        self._name = name
        self._cap = cap
        self._clock = clock

    @property
    def cap(self) -> int:
        return self._cap

    def used_today(self) -> int:
        day = time.strftime("%Y%m%d", time.gmtime(self._clock()))
        return int(self._store.get(f"budget:{self._name}:{day}") or 0)

    def consume(self) -> bool:
        """Use one unit of today's budget. Returns False once the cap is exceeded.

        A cap of 0 or less means "unlimited".
        """
        if self._cap <= 0:
            return True
        day = time.strftime("%Y%m%d", time.gmtime(self._clock()))
        count = self._store.incr(f"budget:{self._name}:{day}", 2 * 86400)
        return count <= self._cap
