"""MongoDB Atlas Vector Search adapter: connect once at startup, then query and upsert.

Each knowledge-base chunk is one document in a normal collection:

    { _id: "web-3fa91c0b22de-0007", embedding: [384 floats], text: "...", source: "website",
      url: "...", title: "...", page: 3, file: "guide.pdf", chunk: 2, doc_id: "..." }

Atlas builds a *vector search index* over the ``embedding`` field. Queries use the
``$vectorSearch`` aggregation stage, which exists only on Atlas (MongoDB cloud). A plain
local or Docker MongoDB cannot run it.

Score scale: for cosine similarity Atlas returns (1 + cosine) / 2, a value between 0 and 1
where unrelated text is about 0.5. The thresholds in this app (MIN_EVIDENCE_SCORE and
MIN_CONTEXT_SCORE) are written for the raw cosine value, so ``query`` converts back with
``cosine = 2 * score - 1``. That keeps the thresholds and the dashboard numbers meaningful.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from app.domain import Passage, passage_from_match

logger = logging.getLogger(__name__)

EMBEDDING_FIELD = "embedding"
_DROP_FROM_METADATA = {"_id", EMBEDDING_FIELD, "score"}


@dataclass(frozen=True)
class VectorItem:
    id: str
    values: list[float]
    metadata: dict[str, Any]


_CHUNK_ID = re.compile(r"^((?:web|doc)-[0-9a-f]{12}-)\d{4}$")


def id_prefix(chunk_id: str) -> str | None:
    """``web-3fa91c0b22de-0007`` -> ``web-3fa91c0b22de-`` (None for ids we did not create)."""
    match = _CHUNK_ID.match(chunk_id)
    return match.group(1) if match else None


def atlas_score_to_cosine(score: float) -> float:
    """Convert Atlas' (1 + cosine) / 2 back to the cosine similarity (-1 to 1, usually 0 to 1)."""
    return max(0.0, 2.0 * float(score) - 1.0)


class MongoVectorStore:
    def __init__(
        self,
        uri: str,
        db_name: str,
        collection: str,
        index_name: str,
        dimension: int,
        num_candidates: int = 150,
        create_if_missing: bool = True,
        client: Any = None,
    ):
        if client is None:
            from pymongo import MongoClient

            client = MongoClient(uri, serverSelectionTimeoutMS=5000, tz_aware=True)
        self._client = client
        self._db = client[db_name]
        self._collection_name = collection
        self._coll = self._db[collection]
        self._index_name = index_name
        self._dimension = dimension
        self._num_candidates = max(10, num_candidates)
        self._create = create_if_missing
        self._connected = False

    # ---------------------------------------------------------------- setup
    def connect(self) -> None:
        """Check the connection and make sure the vector index exists with the right size."""
        if self._connected:
            return
        self._client.admin.command("ping")

        if self._collection_name not in self._db.list_collection_names():
            # A search index can only be created on a collection that exists.
            self._db.create_collection(self._collection_name)

        existing = list(self._coll.list_search_indexes(self._index_name))
        if not existing:
            if not self._create:
                raise RuntimeError(
                    f"Atlas vector index '{self._index_name}' does not exist on "
                    f"'{self._collection_name}'. Create it in Atlas or set ATLAS_CREATE_INDEX=true."
                )
            from pymongo.operations import SearchIndexModel

            logger.info("Creating Atlas vector index %s (it takes about a minute to build)", self._index_name)
            self._coll.create_search_index(
                model=SearchIndexModel(
                    definition={
                        "fields": [
                            {
                                "type": "vector",
                                "path": EMBEDDING_FIELD,
                                "numDimensions": self._dimension,
                                "similarity": "cosine",
                            }
                        ]
                    },
                    name=self._index_name,
                    type="vectorSearch",
                )
            )
        else:
            self._check_dimension(existing[0])
            if not existing[0].get("queryable", True):
                logger.warning(
                    "Atlas vector index %s is still building: searches may be empty", self._index_name
                )
        self._connected = True

    def _check_dimension(self, info: dict[str, Any]) -> None:
        definition = info.get("latestDefinition") or info.get("definition") or {}
        for field in definition.get("fields", []):
            if field.get("type") == "vector" and field.get("path") == EMBEDDING_FIELD:
                size = field.get("numDimensions")
                if size != self._dimension:
                    raise RuntimeError(
                        f"Atlas vector index '{self._index_name}' expects {size} dimensions, but the "
                        f"embedding model produces {self._dimension}. Use a new ATLAS_VECTOR_INDEX "
                        "(and collection) when you change the embedding model."
                    )

    @property
    def collection(self) -> Any:
        if not self._connected:
            self.connect()
        return self._coll

    # ---------------------------------------------------------------- search
    def query(self, vector: list[float], top_k: int, min_score: float = 0.0) -> list[Passage]:
        pipeline = [
            {
                "$vectorSearch": {
                    "index": self._index_name,
                    "path": EMBEDDING_FIELD,
                    "queryVector": vector,
                    "numCandidates": max(self._num_candidates, top_k * 10),
                    "limit": top_k,
                }
            },
            {"$addFields": {"score": {"$meta": "vectorSearchScore"}}},
            {"$unset": EMBEDDING_FIELD},
        ]
        passages = []
        for doc in self.collection.aggregate(pipeline):
            metadata = {k: v for k, v in doc.items() if k not in _DROP_FROM_METADATA}
            passages.append(passage_from_match(metadata, atlas_score_to_cosine(doc.get("score", 0.0))))
        return [p for p in passages if p.score >= min_score]

    # ---------------------------------------------------------------- write
    def upsert(self, items: Iterable[VectorItem], batch_size: int = 100) -> int:
        from pymongo import ReplaceOne

        total = 0
        batch: list[Any] = []

        def flush() -> int:
            if not batch:
                return 0
            self.collection.bulk_write(batch, ordered=False)
            count = len(batch)
            batch.clear()
            return count

        for item in items:
            document = {**item.metadata, "_id": item.id, EMBEDDING_FIELD: item.values}
            batch.append(ReplaceOne({"_id": item.id}, document, upsert=True))
            if len(batch) >= batch_size:
                total += flush()
        return total + flush()

    def delete_ids(self, ids: list[str]) -> int:
        """Delete chunks by id."""
        if not ids:
            return 0
        return int(self.collection.delete_many({"_id": {"$in": ids}}).deleted_count)

    def delete_stale(self, prefix: str, keep_ids: set[str]) -> int:
        """Delete chunks whose id starts with ``prefix`` but is not in ``keep_ids``."""
        query: dict[str, Any] = {"_id": {"$regex": "^" + re.escape(prefix)}}
        if keep_ids:
            query["_id"]["$nin"] = list(keep_ids)
        return int(self.collection.delete_many(query).deleted_count)

    def count(self) -> int:
        return int(self.collection.estimated_document_count())

    def iter_documents(self, collection: str | None = None) -> Iterable[dict[str, Any]]:
        """Every chunk (without its vector) from ``collection``, or from this store's own collection."""
        source = self._db[collection] if collection else self.collection
        yield from source.find({}, {EMBEDDING_FIELD: 0})

    def list_sources(self) -> list[dict[str, Any]]:
        """One row per source (a website page or a PDF file) with its number of chunks.

        Reads every chunk once, so it suits knowledge bases of up to tens of thousands of chunks.
        """
        pipeline = [
            {
                "$group": {
                    "_id": {"source": "$source", "url": "$url", "file": "$file", "doc_id": "$doc_id"},
                    "chunks": {"$sum": 1},
                    "title": {"$first": "$title"},
                    "pages": {"$max": "$page"},
                    "sample_id": {"$min": "$_id"},
                    "ingested_at": {"$max": "$ingested_at"},
                }
            }
        ]
        rows = []
        for doc in self.collection.aggregate(pipeline, allowDiskUse=True):
            key = doc.get("_id") or {}
            rows.append(
                {
                    "source": key.get("source"),
                    "url": key.get("url"),
                    "file": key.get("file"),
                    "doc_id": key.get("doc_id"),
                    "title": doc.get("title"),
                    "chunks": int(doc.get("chunks", 0)),
                    "pages": doc.get("pages"),
                    "prefix": id_prefix(str(doc.get("sample_id", ""))),
                    "ingested_at": doc.get("ingested_at"),
                }
            )
        return rows


def vector_store_from_settings(settings: Any) -> MongoVectorStore:
    return MongoVectorStore(
        uri=settings.mongo_uri,
        db_name=settings.mongo_db,
        collection=settings.atlas_vector_collection,
        index_name=settings.atlas_vector_index,
        dimension=settings.embed_dim,
        num_candidates=settings.atlas_num_candidates,
        create_if_missing=settings.atlas_create_index,
    )
