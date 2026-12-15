"""Shared indexing logic for the ingestion scripts."""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol

from app.services.vector_store import VectorItem

logger = logging.getLogger(__name__)

EMBED_BATCH = 64


class _Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


class _Store(Protocol):
    def upsert(self, items: Any, batch_size: int = ...) -> int: ...

    def delete_stale(self, prefix: str, keep_ids: set[str]) -> int: ...


@dataclass(frozen=True)
class Chunk:
    embed_text: str  # what gets embedded (title + chunk, for better matching)
    metadata: dict[str, Any]  # what gets stored; must include "text"


@dataclass(frozen=True)
class IndexResult:
    upserted: int
    deleted: int


def stable_prefix(kind: str, key: str) -> str:
    """A deterministic id prefix such as ``web-3fa91c0b22de-``."""
    return f"{kind}-{hashlib.sha1(key.encode('utf-8')).hexdigest()[:12]}-"


def index_chunks(embedder: _Embedder, store: _Store, id_prefix: str, chunks: list[Chunk]) -> IndexResult:
    """Embed and upsert chunks, then delete older chunks that share the prefix.

    Embeddings are computed first, so a failure never removes the previous version.
    """
    ids = [f"{id_prefix}{i:04d}" for i in range(len(chunks))]
    vectors: list[list[float]] = []
    for start in range(0, len(chunks), EMBED_BATCH):
        batch = chunks[start : start + EMBED_BATCH]
        vectors.extend(embedder.embed([c.embed_text for c in batch]))

    indexed_at = datetime.now(UTC).isoformat(timespec="seconds")  # shown in the dashboard's knowledge table
    items = [
        VectorItem(id=i, values=v, metadata={**c.metadata, "ingested_at": indexed_at})
        for i, v, c in zip(ids, vectors, chunks, strict=True)
    ]
    upserted = store.upsert(items)
    try:
        deleted = store.delete_stale(id_prefix, set(ids))
    except Exception:  # noqa: BLE001
        logger.warning("Could not remove stale chunks for %s", id_prefix, exc_info=True)
        deleted = 0
    return IndexResult(upserted=upserted, deleted=deleted)


def index_embedded(embedder: _Embedder, store: _Store, pairs: list[tuple[str, Chunk]]) -> int:
    """Embed and upsert chunks that already have their final ids (used when re-embedding)."""
    vectors = embedder.embed([chunk.embed_text for _, chunk in pairs])
    items = [
        VectorItem(id=chunk_id, values=vector, metadata=dict(chunk.metadata))
        for (chunk_id, chunk), vector in zip(pairs, vectors, strict=True)
    ]
    return store.upsert(items)


def connect_services() -> tuple[Any, Any, Any]:
    """Create (embedder, store, answer cache) from the environment for CLI scripts."""
    from app.config import get_settings
    from app.infra.answer_cache import AnswerCache
    from app.infra.kv import build_kv
    from app.services.embeddings import build_embedder
    from app.services.vector_store import vector_store_from_settings

    settings = get_settings()
    if not settings.mongo_uri:
        raise SystemExit("MONGO_URI (your MongoDB Atlas connection string) is not set. Check your .env file.")

    if settings.use_system_truststore:
        try:
            import truststore

            truststore.inject_into_ssl()
        except ImportError:
            pass

    embedder = build_embedder(settings)
    embedder.warm_up()
    store = vector_store_from_settings(settings)
    store.connect()
    cache = AnswerCache(build_kv(settings.redis_url or None, settings.redis_prefix), 1)
    return embedder, store, cache
