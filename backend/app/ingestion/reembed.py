"""Copy every chunk from an old collection into the current one, embedding it with the current model.

Needed once when the embedding model changes (for example MiniLM, 384 dimensions, to OpenAI
text-embedding-3-small, 1536 dimensions): vectors from different models cannot be mixed, so the
new model gets a new collection and index and the stored chunk text is embedded again. No PDF or
website has to be uploaded again.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from typing import Any, Protocol

from app.ingestion.pipeline import EMBED_BATCH, Chunk, index_embedded

logger = logging.getLogger(__name__)


class _Source(Protocol):
    def iter_documents(self, collection: str | None = None) -> Iterable[dict[str, Any]]: ...

    def upsert(self, items: Any, batch_size: int = ...) -> int: ...


def chunk_from_document(doc: dict[str, Any]) -> tuple[str, Chunk] | None:
    """(id, Chunk) for a stored chunk, or None when it has no text."""
    metadata = {k: v for k, v in doc.items() if k not in ("_id", "embedding", "score")}
    text = str(metadata.get("text") or "").strip()
    if not text or not doc.get("_id"):
        return None
    title = str(metadata.get("title") or metadata.get("file") or "")
    return str(doc["_id"]), Chunk(embed_text=f"{title}\n{text}" if title else text, metadata=metadata)


def reembed(embedder: Any, store: _Source, source_collection: str, batch_size: int = EMBED_BATCH) -> int:
    """Embed and store every chunk of ``source_collection``. Returns how many chunks were written."""
    written = 0
    batch: list[tuple[str, Chunk]] = []

    def flush() -> None:
        nonlocal written
        if batch:
            written += index_embedded(embedder, store, batch)
            logger.info("Re-embedded %d chunks so far", written)
            batch.clear()

    for doc in store.iter_documents(source_collection):
        pair = chunk_from_document(doc)
        if pair is None:
            continue
        batch.append(pair)
        if len(batch) >= batch_size:
            flush()
    flush()
    return written
