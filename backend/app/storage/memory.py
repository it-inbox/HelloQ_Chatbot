"""In-memory repository: tests and local development. Data is lost on restart."""

from __future__ import annotations

import re
import threading
from collections import Counter
from datetime import datetime
from typing import Any

from app.storage.repository import fill_days, safe_outcome, summarize, utcnow


class MemoryRepo:
    def __init__(self, max_turns: int = 5000):
        self._max_turns = max_turns
        self._turns: list[dict[str, Any]] = []
        self._convs: dict[str, dict[str, Any]] = {}
        self._docs: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def ensure_indexes(self) -> None:
        return None

    # ---------- chat log ----------
    def record_turn(self, turn: dict[str, Any]) -> None:
        turn = {**turn, "outcome": safe_outcome(turn.get("outcome", ""))}
        with self._lock:
            self._turns.append(turn)
            if len(self._turns) > self._max_turns:
                del self._turns[: len(self._turns) - self._max_turns]
            conv = self._convs.get(turn["conv_id"])
            if conv is None:
                conv = {
                    "conv_id": turn["conv_id"],
                    "started_at": turn["ts"],
                    "first_question": turn["question"],
                    "session": turn.get("session", ""),
                    "turns": 0,
                    "outcomes": {},
                }
                self._convs[turn["conv_id"]] = conv
            conv["last_at"] = turn["ts"]
            conv["turns"] += 1
            conv["outcomes"][turn["outcome"]] = conv["outcomes"].get(turn["outcome"], 0) + 1
            live = {t["conv_id"] for t in self._turns}
            for stale in [cid for cid in self._convs if cid not in live]:
                del self._convs[stale]

    def stats(self, since: datetime, days: int) -> dict[str, Any]:
        with self._lock:
            rows = [t for t in self._turns if t["ts"] >= since]
        outcomes = dict(Counter(t["outcome"] for t in rows))
        per_day: dict[str, dict[str, int]] = {}
        for t in rows:
            day = per_day.setdefault(t["ts"].strftime("%Y-%m-%d"), {"turns": 0, "no_info": 0})
            day["turns"] += 1
            day["no_info"] += t["outcome"] == "no_info"
        fresh = [t for t in rows if not t.get("cached")]
        return summarize(
            outcomes=outcomes,
            turns=len(rows),
            conversations=len({t["conv_id"] for t in rows}),
            cached=sum(1 for t in rows if t.get("cached")),
            images=sum(1 for t in rows if t.get("has_image")),
            latency_sum=float(sum(t.get("latency_ms", 0) for t in fresh)),
            latency_n=len(fresh),
            per_day=fill_days(since, days, per_day),
        )

    def list_conversations(
        self, skip: int, limit: int, outcome: str | None, search: str | None
    ) -> dict[str, Any]:
        with self._lock:
            convs = list(self._convs.values())
            turns = list(self._turns)
        if outcome:
            convs = [c for c in convs if c["outcomes"].get(outcome, 0) > 0]
        if search:
            needle = search.lower()
            hits = {t["conv_id"] for t in turns if needle in t["question"].lower()}
            convs = [c for c in convs if c["conv_id"] in hits]
        convs.sort(key=lambda c: c["last_at"], reverse=True)
        return {"total": len(convs), "items": [dict(c) for c in convs[skip : skip + limit]]}

    def get_conversation(self, conv_id: str) -> dict[str, Any] | None:
        with self._lock:
            conv = self._convs.get(conv_id)
            turns = sorted((t for t in self._turns if t["conv_id"] == conv_id), key=lambda t: t["ts"])
        if conv is None:
            return None
        return {"conversation": dict(conv), "turns": [dict(t) for t in turns]}

    def unanswered(self, since: datetime, skip: int, limit: int) -> dict[str, Any]:
        with self._lock:
            rows = sorted(
                (t for t in self._turns if t["outcome"] in ("no_info", "sensitive") and t["ts"] >= since),
                key=lambda t: t["ts"],
            )
        groups: dict[str, dict[str, Any]] = {}
        for t in rows:
            g = groups.setdefault(
                t["question_key"], {"count": 0, "scores": [], "question": "", "last_seen": t["ts"]}
            )
            g["count"] += 1
            g["scores"].append(t.get("top_score", 0.0))
            g["question"] = t["question"]
            g["last_seen"] = t["ts"]
        out = [
            {
                "question": g["question"],
                "count": g["count"],
                "last_seen": g["last_seen"],
                "avg_top_score": round(sum(g["scores"]) / len(g["scores"]), 3),
            }
            for g in groups.values()
        ]
        out.sort(key=lambda g: (g["count"], g["last_seen"]), reverse=True)
        return {"total": len(out), "items": out[skip : skip + limit]}

    # ---------- documents ----------
    def create_document(self, doc: dict[str, Any]) -> None:
        with self._lock:
            self._docs[doc["id"]] = dict(doc)

    def update_document(self, doc_id: str, **fields: Any) -> None:
        with self._lock:
            if doc_id in self._docs:
                self._docs[doc_id].update(fields, updated_at=utcnow())

    def list_documents(self) -> list[dict[str, Any]]:
        with self._lock:
            docs = [dict(d) for d in self._docs.values()]
        return sorted(docs, key=lambda d: d["uploaded_at"], reverse=True)

    def get_document(self, doc_id: str) -> dict[str, Any] | None:
        with self._lock:
            doc = self._docs.get(doc_id)
            return dict(doc) if doc else None

    def delete_document(self, doc_id: str) -> bool:
        with self._lock:
            return self._docs.pop(doc_id, None) is not None

    def fail_unfinished_documents(self, reason: str) -> int:
        count = 0
        with self._lock:
            for doc in self._docs.values():
                if doc["status"] in ("queued", "processing"):
                    doc.update(status="failed", error=reason, updated_at=utcnow())
                    count += 1
        return count


def search_pattern(text: str) -> str:
    """Case-insensitive, literal match pattern (user input is never used as a regex)."""
    return re.escape(text[:100])
