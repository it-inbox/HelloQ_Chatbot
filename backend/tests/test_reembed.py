from __future__ import annotations

import pytest

from app.domain import EmbeddingUnavailable
from app.ingestion.reembed import chunk_from_document, reembed


class FakeStore:
    def __init__(self, docs):
        self.docs = docs
        self.asked = None
        self.items = []

    def iter_documents(self, collection=None):
        self.asked = collection
        yield from self.docs

    def upsert(self, items, batch_size=100):
        items = list(items)
        self.items.extend(items)
        return len(items)


class FakeEmbedder:
    def __init__(self):
        self.batches = []

    def embed(self, texts):
        self.batches.append(list(texts))
        return [[float(len(t)), 0.0] for t in texts]


def doc(i, **kw):
    base = {
        "_id": f"doc-aaaaaaaaaaaa-{i:04d}",
        "text": f"text {i}",
        "title": "Guide",
        "page": i,
        "embedding": [9.0],
    }
    return {**base, **kw}


def test_chunk_from_document_keeps_metadata_and_drops_the_old_vector():
    chunk_id, chunk = chunk_from_document(doc(1, source="document", ingested_at="2026-11-01"))
    assert chunk_id == "doc-aaaaaaaaaaaa-0001"
    assert chunk.embed_text == "Guide\ntext 1"
    assert chunk.metadata["page"] == 1 and chunk.metadata["ingested_at"] == "2026-11-01"
    assert "embedding" not in chunk.metadata and "_id" not in chunk.metadata


def test_chunks_without_text_or_id_are_skipped():
    assert chunk_from_document(doc(1, text="  ")) is None
    assert chunk_from_document({"text": "x"}) is None
    assert chunk_from_document(doc(1, title=""))[1].embed_text == "text 1"


def test_reembed_copies_everything_in_batches_with_the_same_ids():
    store, embedder = FakeStore([doc(i) for i in range(5)] + [doc(9, text="")]), FakeEmbedder()
    written = reembed(embedder, store, "kb_chunks", batch_size=2)
    assert written == 5 and store.asked == "kb_chunks"
    assert [len(b) for b in embedder.batches] == [2, 2, 1]
    assert [item.id for item in store.items] == [f"doc-aaaaaaaaaaaa-{i:04d}" for i in range(5)]
    assert store.items[0].values == [float(len("Guide\ntext 0")), 0.0]


def test_reembed_stops_cleanly_if_the_embedding_service_fails():
    class Failing(FakeEmbedder):
        def embed(self, texts):
            raise EmbeddingUnavailable("down")

    store = FakeStore([doc(1)])
    with pytest.raises(EmbeddingUnavailable):
        reembed(Failing(), store, "kb_chunks")
    assert store.items == []  # nothing half-written
