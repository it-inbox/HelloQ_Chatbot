"""Embeds a query and searches the vector store."""

from __future__ import annotations

from app.domain import Passage
from app.guardrails.content import is_internal_chunk
from app.services.embeddings import Embedder
from app.services.vector_store import MongoVectorStore


class KnowledgeRetriever:
    def __init__(self, embedder: Embedder, store: MongoVectorStore, min_score: float = 0.30):
        self._embedder = embedder
        self._store = store
        self._min_score = min_score

    def search(self, query: str, top_k: int) -> list[Passage]:
        vector = self._embedder.embed_one(query)
        found = self._store.query(vector, top_k=top_k + 5, min_score=self._min_score)
        # Chunks indexed before the audience tag existed are recognised by their text.
        public = [p for p in found if p.audience != "internal" and not is_internal_chunk(p.text)]
        return public[:top_k]
