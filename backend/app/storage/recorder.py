"""Builds chat-log records and writes them without ever breaking a chat request."""

from __future__ import annotations

import logging
import uuid
from typing import Any

from app.infra.kv import KeyValueStore
from app.infra.security import short_hash
from app.storage.privacy import mask_pii, question_key
from app.storage.repository import ChatRepository, utcnow

logger = logging.getLogger(__name__)


class TurnRecorder:
    def __init__(self, repo: ChatRepository, kv: KeyValueStore, conversation_ttl_seconds: int = 1800):
        self._repo = repo
        self._kv = kv
        self._ttl = max(60, conversation_ttl_seconds)

    @staticmethod
    def _key(session_id: str) -> str:
        return f"conv:{session_id}"

    def conversation_id(self, session_id: str) -> str:
        """The id of the visitor's current conversation (a new one after "New chat" or idle)."""
        key = self._key(session_id)
        conv_id = self._kv.get(key) or uuid.uuid4().hex
        self._kv.set(key, conv_id, self._ttl)
        return conv_id

    def forget(self, session_id: str) -> None:
        self._kv.delete(self._key(session_id))

    def record(
        self,
        *,
        conv_id: str,
        session_id: str,
        question: str,
        answer: str,
        outcome: str,
        top_score: float,
        sources: list[dict[str, Any]],
        video_id: str | None,
        cached: bool,
        has_image: bool,
        latency_ms: int,
    ) -> None:
        """Safe to run as a background task: failures are logged, never raised."""
        try:
            self._repo.record_turn(
                {
                    "turn_id": uuid.uuid4().hex,
                    "conv_id": conv_id,
                    "ts": utcnow(),
                    "session": short_hash(session_id),
                    "question": mask_pii(question, 1000),
                    "question_key": question_key(mask_pii(question, 1000)),
                    "answer": mask_pii(answer, 4000),
                    "outcome": outcome or "error",
                    "top_score": round(float(top_score), 3),
                    "sources": [
                        {k: s.get(k) for k in ("type", "title", "url", "page")} for s in sources[:10]
                    ],
                    "video_id": video_id,
                    "cached": cached,
                    "has_image": has_image,
                    "latency_ms": int(latency_ms),
                }
            )
        except Exception:
            logger.exception("Could not write the chat log (the chat itself was not affected)")
