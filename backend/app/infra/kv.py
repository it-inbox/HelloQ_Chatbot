"""A tiny key-value abstraction: Redis when available, memory otherwise.

Everything stored here is short-lived (rate-limit counters, chat history, cached
answers), so losing it is harmless. If Redis goes down the app keeps working on
the in-memory fallback and retries Redis after a short pause.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from typing import Any, Protocol

logger = logging.getLogger(__name__)


class KeyValueStore(Protocol):
    def get(self, key: str) -> str | None: ...

    def set(self, key: str, value: str, ttl: int) -> None: ...

    def incr(self, key: str, ttl: int) -> int:
        """Increment a counter. The TTL is applied when the counter is created."""
        ...

    def delete(self, key: str) -> None: ...


class MemoryKV:
    """Thread-safe in-process store with per-key expiry and a size cap."""

    def __init__(self, max_keys: int = 50_000, clock: Callable[[], float] = time.monotonic):
        self._data: dict[str, tuple[str, float]] = {}
        self._lock = threading.Lock()
        self._max_keys = max_keys
        self._clock = clock

    def _live_value(self, key: str) -> str | None:
        """Return the value if it has not expired. Caller must hold the lock."""
        item = self._data.get(key)
        if item is None:
            return None
        value, expires_at = item
        if expires_at <= self._clock():
            del self._data[key]
            return None
        return value

    def _make_room(self) -> None:
        """Drop expired keys, then the oldest ones, once the cap is reached."""
        if len(self._data) < self._max_keys:
            return
        now = self._clock()
        for key in [k for k, (_, exp) in self._data.items() if exp <= now]:
            del self._data[key]
        overflow = len(self._data) - self._max_keys + 1
        if overflow > 0:
            for key in list(self._data)[: max(overflow, self._max_keys // 10)]:
                del self._data[key]

    def get(self, key: str) -> str | None:
        with self._lock:
            return self._live_value(key)

    def set(self, key: str, value: str, ttl: int) -> None:
        with self._lock:
            self._make_room()
            self._data[key] = (value, self._clock() + ttl)

    def incr(self, key: str, ttl: int) -> int:
        with self._lock:
            current = self._live_value(key)
            if current is None:
                self._make_room()
                count, expires_at = 1, self._clock() + ttl
            else:
                count, expires_at = int(current) + 1, self._data[key][1]
            self._data[key] = (str(count), expires_at)
            return count

    def delete(self, key: str) -> None:
        with self._lock:
            self._data.pop(key, None)


class RedisKV:
    """Redis-backed store. The client must be created with decode_responses=True."""

    def __init__(self, client: Any, prefix: str = "helloq:"):
        self._client = client
        self._prefix = prefix

    def _k(self, key: str) -> str:
        return f"{self._prefix}{key}"

    def get(self, key: str) -> str | None:
        return self._client.get(self._k(key))

    def set(self, key: str, value: str, ttl: int) -> None:
        self._client.set(self._k(key), value, ex=max(1, int(ttl)))

    def incr(self, key: str, ttl: int) -> int:
        redis_key = self._k(key)
        pipe = self._client.pipeline()
        pipe.incr(redis_key)
        pipe.ttl(redis_key)
        count, remaining = pipe.execute()
        if remaining is None or remaining < 0:  # new key, or a key that lost its expiry
            self._client.expire(redis_key, max(1, int(ttl)))
        return int(count)

    def delete(self, key: str) -> None:
        self._client.delete(self._k(key))


class ResilientKV:
    """Use ``primary``; on connection errors switch to ``fallback`` for a while."""

    def __init__(
        self,
        primary: KeyValueStore,
        fallback: KeyValueStore,
        error_types: tuple[type[BaseException], ...],
        retry_after: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ):
        self._primary = primary
        self._fallback = fallback
        self._errors = error_types
        self._retry_after = retry_after
        self._clock = clock
        self._down_until = 0.0

    def _call(self, name: str, *args: Any) -> Any:
        if self._clock() >= self._down_until:
            try:
                return getattr(self._primary, name)(*args)
            except self._errors as exc:
                self._down_until = self._clock() + self._retry_after
                logger.warning(
                    "Redis unavailable (%s); using in-memory fallback for %.0fs",
                    exc.__class__.__name__,
                    self._retry_after,
                )
        return getattr(self._fallback, name)(*args)

    def get(self, key: str) -> str | None:
        return self._call("get", key)

    def set(self, key: str, value: str, ttl: int) -> None:
        self._call("set", key, value, ttl)

    def incr(self, key: str, ttl: int) -> int:
        return self._call("incr", key, ttl)

    def delete(self, key: str) -> None:
        self._call("delete", key)


def build_kv(redis_url: str | None, prefix: str = "helloq:") -> KeyValueStore:
    """Create the best available store for this environment."""
    memory = MemoryKV()
    if not redis_url:
        logger.info("REDIS_URL not set: using the in-memory store (single process only)")
        return memory
    try:
        import redis
    except ImportError:
        logger.warning("The 'redis' package is not installed: using the in-memory store")
        return memory

    client = redis.Redis.from_url(
        redis_url,
        decode_responses=True,
        socket_connect_timeout=2,
        socket_timeout=2,
    )
    try:
        client.ping()
        logger.info("Connected to Redis")
    except (redis.RedisError, OSError) as exc:
        logger.warning("Redis ping failed (%s); falling back to memory until it recovers", exc)
    return ResilientKV(RedisKV(client, prefix), memory, (redis.RedisError, OSError))
