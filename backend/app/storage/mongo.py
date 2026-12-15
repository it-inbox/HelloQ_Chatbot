"""MongoDB repository (pymongo).

Collections
  turns          one document per question/answer exchange (the analysis data)
  conversations  one document per conversation, updated on every turn (for the list view)
  documents      PDFs uploaded from the dashboard and their ingestion status

pymongo is imported inside ``__init__`` so the rest of the app and the tests do not need it.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from app.storage.memory import search_pattern
from app.storage.repository import fill_days, safe_outcome, summarize, utcnow

logger = logging.getLogger(__name__)


class MongoRepo:
    def __init__(self, uri: str, db_name: str = "helloq", retention_days: int = 90, timeout_ms: int = 3000):
        from pymongo import MongoClient

        self._client = MongoClient(uri, serverSelectionTimeoutMS=timeout_ms, tz_aware=True)
        db = self._client[db_name]
        self._db = db
        self._turns = db["turns"]
        self._convs = db["conversations"]
        self._docs = db["documents"]
        self._retention_seconds = max(0, retention_days) * 86400

    def ensure_indexes(self) -> None:
        """Also proves the connection works (raises if the server cannot be reached)."""
        from pymongo import ASCENDING, DESCENDING

        self._client.admin.command("ping")
        self._ensure_time_index(self._turns, "ts")
        self._ensure_time_index(self._convs, "last_at")
        self._turns.create_index([("conv_id", ASCENDING), ("ts", ASCENDING)], name="conv_ts")
        self._turns.create_index([("outcome", ASCENDING), ("ts", DESCENDING)], name="outcome_ts")
        self._docs.create_index([("uploaded_at", DESCENDING)], name="uploaded_at")

    def _ensure_time_index(self, collection: Any, field: str) -> None:
        """The time index is a TTL index when retention is on, a plain one when it is off.

        Changing CHAT_LOG_RETENTION_DAYS must not stop the app from starting, so an index with
        different options is updated (or replaced) instead of failing with a conflict.
        """
        from pymongo import DESCENDING

        ttl = self._retention_seconds
        wanted = f"{field}_ttl" if ttl else field
        other = field if ttl else f"{field}_ttl"
        existing = collection.index_information()

        if other in existing:
            collection.drop_index(other)
        if wanted not in existing:
            if ttl:
                collection.create_index(field, name=wanted, expireAfterSeconds=ttl)
            else:
                collection.create_index([(field, DESCENDING)], name=wanted)
        elif ttl and existing[wanted].get("expireAfterSeconds") != ttl:
            self._db.command("collMod", collection.name, index={"name": wanted, "expireAfterSeconds": ttl})

    # ---------- chat log ----------
    def record_turn(self, turn: dict[str, Any]) -> None:
        outcome = safe_outcome(turn.get("outcome", ""))
        self._turns.insert_one({**turn, "outcome": outcome})
        self._convs.update_one(
            {"_id": turn["conv_id"]},
            {
                "$setOnInsert": {
                    "started_at": turn["ts"],
                    "first_question": turn["question"],
                    "session": turn.get("session", ""),
                },
                "$set": {"last_at": turn["ts"]},
                "$inc": {"turns": 1, f"outcomes.{outcome}": 1},
            },
            upsert=True,
        )

    def stats(self, since: datetime, days: int) -> dict[str, Any]:
        pipeline = [
            {"$match": {"ts": {"$gte": since}}},
            {
                "$facet": {
                    "outcomes": [{"$group": {"_id": "$outcome", "n": {"$sum": 1}}}],
                    "per_day": [
                        {
                            "$group": {
                                "_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$ts"}},
                                "turns": {"$sum": 1},
                                "no_info": {"$sum": {"$cond": [{"$eq": ["$outcome", "no_info"]}, 1, 0]}},
                            }
                        }
                    ],
                    "totals": [
                        {
                            "$group": {
                                "_id": None,
                                "turns": {"$sum": 1},
                                "cached": {"$sum": {"$cond": [{"$eq": ["$cached", True]}, 1, 0]}},
                                "images": {"$sum": {"$cond": [{"$eq": ["$has_image", True]}, 1, 0]}},
                                "latency_sum": {
                                    "$sum": {"$cond": [{"$eq": ["$cached", True]}, 0, "$latency_ms"]}
                                },
                                "latency_n": {"$sum": {"$cond": [{"$eq": ["$cached", True]}, 0, 1]}},
                            }
                        }
                    ],
                    "conversations": [{"$group": {"_id": "$conv_id"}}, {"$count": "n"}],
                }
            },
        ]
        facets = next(iter(self._turns.aggregate(pipeline)), {})
        totals = (facets.get("totals") or [{}])[0]
        conversations = (facets.get("conversations") or [{"n": 0}])[0]["n"]
        per_day = {row["_id"]: row for row in facets.get("per_day", [])}
        return summarize(
            outcomes={row["_id"]: row["n"] for row in facets.get("outcomes", [])},
            turns=totals.get("turns", 0),
            conversations=conversations,
            cached=totals.get("cached", 0),
            images=totals.get("images", 0),
            latency_sum=float(totals.get("latency_sum", 0)),
            latency_n=totals.get("latency_n", 0),
            per_day=fill_days(since, days, per_day),
        )

    @staticmethod
    def _conv_out(doc: dict[str, Any]) -> dict[str, Any]:
        out = dict(doc)
        out["conv_id"] = out.pop("_id")
        return out

    def list_conversations(
        self, skip: int, limit: int, outcome: str | None, search: str | None
    ) -> dict[str, Any]:
        query: dict[str, Any] = {}
        if outcome:
            query[f"outcomes.{safe_outcome(outcome)}"] = {"$gt": 0}
        if search:
            ids = self._turns.distinct(
                "conv_id", {"question": {"$regex": search_pattern(search), "$options": "i"}}
            )
            query["_id"] = {"$in": ids}
        total = self._convs.count_documents(query)
        cursor = self._convs.find(query).sort("last_at", -1).skip(skip).limit(limit)
        return {"total": total, "items": [self._conv_out(d) for d in cursor]}

    def get_conversation(self, conv_id: str) -> dict[str, Any] | None:
        conv = self._convs.find_one({"_id": conv_id})
        if conv is None:
            return None
        turns = list(self._turns.find({"conv_id": conv_id}, {"_id": 0}).sort("ts", 1))
        return {"conversation": self._conv_out(conv), "turns": turns}

    def unanswered(self, since: datetime, skip: int, limit: int) -> dict[str, Any]:
        pipeline = [
            {"$match": {"ts": {"$gte": since}, "outcome": {"$in": ["no_info", "sensitive"]}}},
            {"$sort": {"ts": 1}},
            {
                "$group": {
                    "_id": "$question_key",
                    "count": {"$sum": 1},
                    "last_seen": {"$max": "$ts"},
                    "question": {"$last": "$question"},
                    "avg_top_score": {"$avg": "$top_score"},
                }
            },
            {"$sort": {"count": -1, "last_seen": -1}},
            {
                "$facet": {
                    "total": [{"$count": "n"}],
                    "items": [{"$skip": skip}, {"$limit": limit}],
                }
            },
        ]
        facets = next(iter(self._turns.aggregate(pipeline)), {})
        total = (facets.get("total") or [{"n": 0}])[0]["n"]
        items = [
            {
                "question": row["question"],
                "count": row["count"],
                "last_seen": row["last_seen"],
                "avg_top_score": round(row.get("avg_top_score") or 0.0, 3),
            }
            for row in facets.get("items", [])
        ]
        return {"total": total, "items": items}

    # ---------- documents ----------
    def create_document(self, doc: dict[str, Any]) -> None:
        self._docs.insert_one({**doc, "_id": doc["id"]})

    def update_document(self, doc_id: str, **fields: Any) -> None:
        self._docs.update_one({"_id": doc_id}, {"$set": {**fields, "updated_at": utcnow()}})

    @staticmethod
    def _doc_out(doc: dict[str, Any]) -> dict[str, Any]:
        out = dict(doc)
        out.pop("_id", None)
        return out

    def list_documents(self) -> list[dict[str, Any]]:
        return [self._doc_out(d) for d in self._docs.find().sort("uploaded_at", -1)]

    def get_document(self, doc_id: str) -> dict[str, Any] | None:
        doc = self._docs.find_one({"_id": doc_id})
        return self._doc_out(doc) if doc else None

    def delete_document(self, doc_id: str) -> bool:
        return self._docs.delete_one({"_id": doc_id}).deleted_count > 0

    def fail_unfinished_documents(self, reason: str) -> int:
        result = self._docs.update_many(
            {"status": {"$in": ["queued", "processing"]}},
            {"$set": {"status": "failed", "error": reason, "updated_at": utcnow()}},
        )
        return result.modified_count
