from __future__ import annotations

import pytest

from app.config import Settings
from app.domain import EmbeddingUnavailable
from app.services.embeddings import Embedder, OpenAIEmbedder, build_embedder

KEY = "sk-test-SECRET-1234567890"


class FakeResponse:
    def __init__(self, status=200, body=None, headers=None):
        self.status_code = status
        self._body = body if body is not None else {}
        self.headers = headers or {}

    def json(self):
        return self._body


def ok(count, dim=4, start=0):
    # rows come back out of order on purpose: the embedder must sort by "index"
    rows = [{"index": i, "embedding": [float(start + i)] * dim} for i in range(count)]
    return FakeResponse(200, {"data": list(reversed(rows))})


class FakeClient:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def post(self, url, json=None, headers=None):
        self.calls.append((url, json, headers))
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def make(client, **kw):
    sleeps = []
    embedder = OpenAIEmbedder(
        KEY, "text-embedding-3-small", kw.pop("dimension", 4), client=client, sleep=sleeps.append, **kw
    )
    return embedder, sleeps


def test_embeds_in_order_and_sends_dimensions_and_auth():
    client = FakeClient(ok(2))
    embedder, _ = make(client)
    vectors = embedder.embed(["a", "b"])
    assert vectors == [[0.0] * 4, [1.0] * 4]
    url, payload, headers = client.calls[0]
    assert url == "https://api.openai.com/v1/embeddings"
    assert payload["model"] == "text-embedding-3-small" and payload["dimensions"] == 4
    assert payload["input"] == ["a", "b"] and headers["Authorization"] == f"Bearer {KEY}"


def test_empty_text_is_replaced_and_empty_list_makes_no_call():
    client = FakeClient(ok(2))
    embedder, _ = make(client)
    assert embedder.embed([]) == [] and client.calls == []
    embedder.embed(["", "  "])
    assert client.calls[0][1]["input"] == [" ", " "]


def test_large_input_is_split_into_batches():
    client = FakeClient(ok(2), ok(2), ok(1))
    embedder, _ = make(client, batch_size=2)
    assert len(embedder.embed(["t"] * 5)) == 5
    assert [len(c[1]["input"]) for c in client.calls] == [2, 2, 1]


def test_retries_rate_limit_then_succeeds():
    client = FakeClient(
        FakeResponse(429, {"error": {"code": "rate_limit_exceeded"}}, {"retry-after": "1"}), ok(1)
    )
    embedder, sleeps = make(client)
    assert embedder.embed(["a"]) == [[0.0] * 4]
    assert len(client.calls) == 2 and sleeps == [1.0]


def test_retries_network_error_then_succeeds():
    client = FakeClient(ConnectionError("boom"), ok(1))
    embedder, sleeps = make(client)
    assert embedder.embed(["a"])[0] == [0.0] * 4
    assert sleeps == [0.5]


def test_gives_up_after_retries_without_leaking_the_key():
    client = FakeClient(
        *[FakeResponse(503, {"error": {"code": "server_error", "message": f"key {KEY}"}})] * 3
    )
    embedder, _ = make(client)
    with pytest.raises(EmbeddingUnavailable) as err:
        embedder.embed(["a"])
    assert "503" in str(err.value) and KEY not in str(err.value) and len(client.calls) == 3


def test_bad_key_is_not_retried_and_not_leaked():
    body = {"error": {"code": "invalid_api_key", "message": f"Incorrect API key provided: {KEY}"}}
    client = FakeClient(FakeResponse(401, body))
    embedder, _ = make(client)
    with pytest.raises(EmbeddingUnavailable) as err:
        embedder.embed(["a"])
    assert len(client.calls) == 1
    assert "401" in str(err.value) and "invalid_api_key" in str(err.value) and KEY not in str(err.value)


def test_wrong_dimension_is_reported_clearly():
    client = FakeClient(ok(1, dim=8))
    embedder, _ = make(client, dimension=4)
    with pytest.raises(EmbeddingUnavailable, match="EMBED_DIM"):
        embedder.embed(["a"])


def test_garbage_response_is_reported():
    embedder, _ = make(FakeClient(FakeResponse(200, {"nope": 1})))
    with pytest.raises(EmbeddingUnavailable, match="not understood"):
        embedder.embed(["a"])


def test_embed_one_caches_repeated_questions():
    client = FakeClient(ok(1))
    embedder, _ = make(client)
    first = embedder.embed_one("How do I log out?")
    again = embedder.embed_one("How do I log out?")
    assert first == again and len(client.calls) == 1


def test_cache_is_bounded():
    client = FakeClient(*[ok(1) for _ in range(5)])
    embedder, _ = make(client, cache_size=2)
    for text in "abc":
        embedder.embed_one(text)
    embedder.embed_one("a")  # evicted, so it is fetched again
    assert len(client.calls) == 4


def test_warm_up_fails_loudly_on_a_bad_setup():
    embedder, _ = make(FakeClient(FakeResponse(401, {"error": {"code": "invalid_api_key"}})))
    with pytest.raises(EmbeddingUnavailable):
        embedder.warm_up()


def test_ada_model_does_not_send_dimensions():
    client = FakeClient(ok(1, dim=4))
    embedder = OpenAIEmbedder(KEY, "text-embedding-ada-002", 4, client=client, sleep=lambda s: None)
    embedder.embed(["a"])
    assert "dimensions" not in client.calls[0][1]


def settings(**kw):
    return Settings(_env_file=None, **kw)


def test_build_embedder_chooses_by_provider():
    assert isinstance(build_embedder(settings(openai_api_key="k")), OpenAIEmbedder)
    local = build_embedder(settings(embed_provider="local", embed_model="m", embed_dim=384))
    assert isinstance(local, Embedder) and local.dimension == 384
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        build_embedder(settings())
    with pytest.raises(ValueError, match="EMBED_PROVIDER"):
        build_embedder(settings(embed_provider="nope", openai_api_key="k"))


def test_providers_configured_needs_the_openai_key_unless_local():
    base = {"groq_api_key": "g", "mongo_uri": "mongodb+srv://x"}
    assert not settings(**base).providers_configured
    assert settings(**base, openai_api_key="k").providers_configured
    assert settings(**base, embed_provider="local").providers_configured
