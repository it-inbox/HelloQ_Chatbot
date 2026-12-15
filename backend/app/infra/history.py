"""Server-side conversation history, keyed by session id.

The server owns the history so a browser cannot forge earlier "assistant" turns
or send huge payloads. It expires automatically (see HISTORY_TTL_SECONDS).
"""

from __future__ import annotations

import json

from app.infra.kv import KeyValueStore


class HistoryStore:
    def __init__(
        self,
        store: KeyValueStore,
        ttl_seconds: int = 1800,
        max_messages: int = 12,
        max_chars: int = 2000,
    ):
        self._store = store
        self._ttl = ttl_seconds
        self._max_messages = max_messages
        self._max_chars = max_chars

    @staticmethod
    def _key(session_id: str) -> str:
        return f"history:{session_id}"

    def load(self, session_id: str) -> list[dict[str, str]]:
        raw = self._store.get(self._key(session_id))
        if not raw:
            return []
        try:
            data = json.loads(raw)
        except ValueError:
            return []
        if not isinstance(data, list):
            return []
        messages = [
            {"role": m["role"], "content": m["content"], **({"grounded": True} if m.get("grounded") else {})}
            for m in data
            if isinstance(m, dict)
            and m.get("role") in ("user", "assistant")
            and isinstance(m.get("content"), str)
        ]
        return messages[-self._max_messages :]

    def append_exchange(
        self, session_id: str, user_text: str, assistant_text: str, grounded: bool = False
    ) -> None:
        """``grounded`` marks an answer built from the knowledge base; only those can be expanded."""
        messages = self.load(session_id)
        messages.append({"role": "user", "content": user_text[: self._max_chars]})
        reply: dict[str, object] = {"role": "assistant", "content": assistant_text[: self._max_chars]}
        if grounded:
            reply["grounded"] = True
        messages.append(reply)
        self._store.set(
            self._key(session_id),
            json.dumps(messages[-self._max_messages :]),
            self._ttl,
        )

    def clear(self, session_id: str) -> None:
        self._store.delete(self._key(session_id))
