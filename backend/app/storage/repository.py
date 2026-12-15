"""The storage interface used by the chat route and the admin API.

Two implementations exist: MemoryRepo (tests, local development) and MongoRepo
(production). Both return plain dicts and behave the same, so the rest of the app
never imports pymongo.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

KNOWN_OUTCOMES = (
    "answered",
    "web_answered",
    "contextual_answered",
    "no_info",
    "off_topic",
    "sensitive",
    "smalltalk",
    "blocked",
    "budget",
    "error",
)
DOCUMENT_STATUSES = ("queued", "processing", "done", "failed")
_OUTCOME_SAFE = re.compile(r"^[a-z_]{1,20}$")


def safe_outcome(value: str) -> str:
    """Outcome names become Mongo field names, so only plain lowercase words are allowed."""
    return value if _OUTCOME_SAFE.match(value or "") else "error"


def utcnow() -> datetime:
    return datetime.now(UTC)


def since_days(days: int, now: datetime | None = None) -> datetime:
    """Start of the UTC day ``days - 1`` days ago, so ``days=1`` means "today"."""
    now = now or utcnow()
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return start - timedelta(days=max(1, days) - 1)


def fill_days(since: datetime, days: int, counts: dict[str, dict[str, int]]) -> list[dict[str, Any]]:
    """One entry per day, including days with no traffic, so charts have no gaps."""
    rows = []
    for offset in range(max(1, days)):
        label = (since + timedelta(days=offset)).strftime("%Y-%m-%d")
        row = counts.get(label, {})
        rows.append({"date": label, "turns": row.get("turns", 0), "no_info": row.get("no_info", 0)})
    return rows


def summarize(
    outcomes: dict[str, int],
    turns: int,
    conversations: int,
    cached: int,
    images: int,
    latency_sum: float,
    latency_n: int,
    per_day: list[dict[str, Any]],
) -> dict[str, Any]:
    answered = (
        outcomes.get("answered", 0) + outcomes.get("web_answered", 0) + outcomes.get("contextual_answered", 0)
    )
    attempted = answered + outcomes.get("no_info", 0)
    return {
        "turns": turns,
        "conversations": conversations,
        "outcomes": outcomes,
        # Of the real questions (not greetings/blocked), how many got an answer.
        "answer_rate": round(answered / attempted, 4) if attempted else None,
        "avg_latency_ms": round(latency_sum / latency_n) if latency_n else None,
        "cache_rate": round(cached / turns, 4) if turns else None,
        "image_turns": images,
        "per_day": per_day,
    }


class ChatRepository(Protocol):
    """What the app needs from a database."""

    def ensure_indexes(self) -> None: ...

    # --- chat log ---
    def record_turn(self, turn: dict[str, Any]) -> None: ...

    def stats(self, since: datetime, days: int) -> dict[str, Any]: ...

    def list_conversations(
        self, skip: int, limit: int, outcome: str | None, search: str | None
    ) -> dict[str, Any]: ...

    def get_conversation(self, conv_id: str) -> dict[str, Any] | None: ...

    def unanswered(self, since: datetime, skip: int, limit: int) -> dict[str, Any]: ...  # {total, items}

    # --- documents (PDFs uploaded from the dashboard) ---
    def create_document(self, doc: dict[str, Any]) -> None: ...

    def update_document(self, doc_id: str, **fields: Any) -> None: ...

    def list_documents(self) -> list[dict[str, Any]]: ...

    def get_document(self, doc_id: str) -> dict[str, Any] | None: ...

    def delete_document(self, doc_id: str) -> bool: ...

    def fail_unfinished_documents(self, reason: str) -> int: ...
