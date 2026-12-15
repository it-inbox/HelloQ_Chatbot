"""Text embeddings: OpenAI ``text-embedding-3-small`` (default) or a local sentence-transformers model.

Both classes expose the same three methods (``warm_up``, ``embed``, ``embed_one``), so the rest of the
app does not care which one it gets. Pick one with EMBED_PROVIDER=openai|local.

The OpenAI embedder talks to the REST API with ``httpx`` (no extra SDK). Failures never leak the API
key: error messages carry only the HTTP status and OpenAI's error code.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from typing import Any

from app.domain import EmbeddingUnavailable

logger = logging.getLogger(__name__)

__all__ = ["Embedder", "EmbeddingUnavailable", "OpenAIEmbedder", "build_embedder"]

_MAX_CHARS = 24_000  # far below the 8,191-token input limit; protects against pathological input
_RETRY_STATUS = {408, 409, 429, 500, 502, 503, 504}


class OpenAIEmbedder:
    """Embeddings from the OpenAI API (also works with any OpenAI-compatible ``/embeddings`` endpoint)."""

    def __init__(
        self,
        api_key: str,
        model: str = "text-embedding-3-small",
        dimension: int = 1536,
        *,
        base_url: str = "https://api.openai.com/v1",
        timeout: float = 15.0,
        retries: int = 3,
        batch_size: int = 64,
        cache_size: int = 512,
        client: Any = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.model_name = model
        self.dimension = dimension
        self._api_key = api_key
        self._url = base_url.rstrip("/") + "/embeddings"
        self._timeout = timeout
        self._retries = max(1, retries)
        self._batch_size = max(1, batch_size)
        self._client = client
        self._sleep = sleep
        self._cache: OrderedDict[str, list[float]] = OrderedDict()
        self._cache_size = max(0, cache_size)
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ http
    def _http(self) -> Any:
        if self._client is None:
            import httpx

            self._client = httpx.Client(timeout=self._timeout)
        return self._client

    def _payload(self, batch: list[str]) -> dict[str, Any]:
        payload: dict[str, Any] = {"model": self.model_name, "input": batch, "encoding_format": "float"}
        if self.model_name.startswith("text-embedding-3"):
            payload["dimensions"] = self.dimension  # only the 3-series can return shorter vectors
        return payload

    @staticmethod
    def _error_code(response: Any) -> str:
        try:
            error = response.json().get("error") or {}
            return str(error.get("code") or error.get("type") or "")[:60]
        except Exception:  # noqa: BLE001
            return ""

    def _request(self, batch: list[str]) -> list[list[float]]:
        headers = {"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"}
        last = "no response"
        for attempt in range(1, self._retries + 1):
            try:
                response = self._http().post(self._url, json=self._payload(batch), headers=headers)
            except Exception as exc:  # noqa: BLE001  (timeouts, DNS, connection resets)
                last = exc.__class__.__name__
            else:
                if response.status_code == 200:
                    return self._parse(response, len(batch))
                code = self._error_code(response)
                last = f"HTTP {response.status_code}" + (f" ({code})" if code else "")
                if response.status_code not in _RETRY_STATUS:
                    raise EmbeddingUnavailable(f"OpenAI embeddings request rejected: {last}")
                retry_after = response.headers.get("retry-after", "") if hasattr(response, "headers") else ""
                if retry_after.replace(".", "", 1).isdigit():
                    self._sleep(min(float(retry_after), 5.0))
                    continue
            if attempt < self._retries:
                self._sleep(0.5 * 2 ** (attempt - 1))
        raise EmbeddingUnavailable(f"OpenAI embeddings request failed after {self._retries} tries: {last}")

    def _parse(self, response: Any, expected: int) -> list[list[float]]:
        try:
            rows = sorted(response.json()["data"], key=lambda r: r["index"])
            vectors = [list(map(float, r["embedding"])) for r in rows]
        except Exception as exc:  # noqa: BLE001
            raise EmbeddingUnavailable("OpenAI embeddings response was not understood") from exc
        if len(vectors) != expected or any(len(v) != self.dimension for v in vectors):
            got = len(vectors[0]) if vectors else 0
            raise EmbeddingUnavailable(
                f"OpenAI returned {len(vectors)} vectors of {got} dimensions; expected {expected} of "
                f"{self.dimension}. Check EMBED_MODEL and EMBED_DIM."
            )
        return vectors

    # ------------------------------------------------------------------ public
    def warm_up(self) -> None:
        """Fail at start-up (not on the first visitor) if the key, model or dimension is wrong."""
        self.embed(["warm up"])

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        cleaned = [(t or " ").strip()[:_MAX_CHARS] or " " for t in texts]
        out: list[list[float]] = []
        for start in range(0, len(cleaned), self._batch_size):
            out.extend(self._request(cleaned[start : start + self._batch_size]))
        return out

    def embed_one(self, text: str) -> list[float]:
        key = (text or "").strip()
        if self._cache_size:
            with self._lock:
                if key in self._cache:
                    self._cache.move_to_end(key)
                    return list(self._cache[key])
        vector = self.embed([text])[0]
        if self._cache_size:
            with self._lock:
                self._cache[key] = vector
                while len(self._cache) > self._cache_size:
                    self._cache.popitem(last=False)
        return vector


class Embedder:
    """Local sentence embeddings (no API key, no per-request cost, but a ~300 MB model per worker)."""

    def __init__(self, model_name: str, dimension: int):
        self.model_name = model_name
        self.dimension = dimension
        self._model: Any = None
        self._lock = threading.Lock()

    def _load(self) -> Any:
        with self._lock:
            if self._model is None:
                from sentence_transformers import SentenceTransformer

                logger.info("Loading embedding model %s", self.model_name)
                model = SentenceTransformer(self.model_name)
                actual = model.get_sentence_embedding_dimension()
                if actual != self.dimension:
                    raise ValueError(
                        f"{self.model_name} produces {actual}-dimensional vectors but "
                        f"EMBED_DIM={self.dimension}. Fix EMBED_DIM and use a new Atlas vector index "
                        "with the same dimension."
                    )
                self._model = model
            return self._model

    def warm_up(self) -> None:
        self._load()

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        vectors = self._load().encode(
            texts,
            normalize_embeddings=True,
            batch_size=32,
            show_progress_bar=False,
        )
        return vectors.tolist()

    def embed_one(self, text: str) -> list[float]:
        return self.embed([text])[0]


def build_embedder(settings: Any) -> OpenAIEmbedder | Embedder:
    """The embedder chosen by EMBED_PROVIDER. Raises a clear error if OpenAI is chosen without a key."""
    provider = (settings.embed_provider or "openai").lower()
    if provider == "local":
        return Embedder(settings.embed_model, settings.embed_dim)
    if provider != "openai":
        raise ValueError(f"EMBED_PROVIDER must be 'openai' or 'local', not '{settings.embed_provider}'")
    if not settings.openai_api_key:
        raise ValueError("OPENAI_API_KEY is not set (EMBED_PROVIDER=openai). Add it to your environment.")
    return OpenAIEmbedder(
        settings.openai_api_key,
        settings.embed_model,
        settings.embed_dim,
        base_url=settings.openai_base_url,
        timeout=settings.embed_timeout_seconds,
    )
