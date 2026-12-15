"""API tests with a fake pipeline. Skipped automatically if FastAPI is not installed."""

import base64

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
pytest.importorskip("pydantic_settings")

from fastapi.testclient import TestClient  # noqa: E402

from app.admin.auth import AdminAuth, hash_password  # noqa: E402
from app.config import Settings  # noqa: E402
from app.container import Container, Limits  # noqa: E402
from app.infra.answer_cache import AnswerCache  # noqa: E402
from app.infra.history import HistoryStore  # noqa: E402
from app.infra.kv import MemoryKV  # noqa: E402
from app.infra.rate_limit import DailyBudget, RateLimiter  # noqa: E402
from app.infra.security import SessionTokens  # noqa: E402
from app.main import create_app  # noqa: E402
from app.storage.memory import MemoryRepo  # noqa: E402
from app.storage.recorder import TurnRecorder  # noqa: E402

ADMIN_PASSWORD = "a-long-admin-password"


class FakeGraph:
    def __init__(self):
        self.calls = []

    def invoke(self, state):
        self.calls.append(state)
        return {
            "answer": "Open **Settings**.",
            "outcome": "answered",
            "passages": [],
            "video": None,
        }


class FakeEmbedder:
    def embed(self, texts):
        return [[0.1, 0.2]] * len(texts)


class FakeStore:
    def __init__(self):
        self.items, self.deleted = [], []

    def upsert(self, items, batch_size=50):
        self.items = list(items)
        return len(self.items)

    def delete_ids(self, ids):
        self.deleted_ids = list(ids)
        return len(ids)

    sources: list = []  # what list_sources() reports (the knowledge base contents)

    def delete_stale(self, prefix, keep_ids):
        self.deleted.append(prefix)
        return 1 if any(s.get("prefix") == prefix for s in self.sources) else 0

    def list_sources(self):
        return list(self.sources)


class FakeGroq:
    def describe_image(self, data_url):
        return "A settings screen"

    def transcribe(self, data, content_type):
        return "hello there"

    def speak(self, text):
        import io
        import wave

        out = io.BytesIO()
        with wave.open(out, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(24000)
            w.writeframes(b"\x00\x00" * 100)
        return out.getvalue()


def make_client(ready=True, **overrides):
    settings = Settings(
        _env_file=None,
        session_secret="s" * 40,
        rate_chat_per_session_minute=overrides.pop("per_session", 100),
        rate_session_creates_per_ip_minute=overrides.pop("sessions", 100),
        api_token=overrides.pop("api_token", ""),
        admin_password_hash=hash_password(ADMIN_PASSWORD, iterations=1000),
        **overrides,
    )
    kv = MemoryKV()
    graph = FakeGraph()
    repo = MemoryRepo()
    container = Container(
        settings=settings,
        kv=kv,
        tokens=SessionTokens(settings.session_secret, 3600),
        limiter=RateLimiter(kv),
        limits=Limits.from_settings(settings),
        budget=DailyBudget(kv, "llm", 100),
        history=HistoryStore(kv),
        cache=AnswerCache(kv, 60),
        repo=repo,
        recorder=TurnRecorder(repo, kv),
        admin=AdminAuth(settings.admin_username, settings.admin_password_hash, settings.session_secret),
        embedder=FakeEmbedder(),
        vector_store=FakeStore(),
        groq=FakeGroq(),
        graph=graph,
        ready=ready,
        not_ready_reason="" if ready else "no keys",
    )
    client = TestClient(create_app(settings, container))
    client.container = container  # handy for assertions
    return client, graph


def session(client) -> dict:
    token = client.post("/api/session").json()["token"]
    return {"X-Session-Token": token}


def test_health_ready_and_index():
    client, _ = make_client()
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/ready").status_code == 200
    page = client.get("/")
    assert page.status_code == 200 and "Qbot" in page.text
    assert "frame-ancestors 'self'" in page.headers["content-security-policy"]
    assert page.headers["x-content-type-options"] == "nosniff"
    assert client.get("/static/js/main.js").status_code == 200

    not_ready, _ = make_client(ready=False)
    assert not_ready.get("/ready").status_code == 503
    assert not_ready.post("/api/chat", json={"message": "hi"}, headers=session(not_ready)).status_code == 503


def test_chat_requires_a_session():
    client, _ = make_client()
    assert client.post("/api/chat", json={"message": "hello"}).status_code == 401
    assert (
        client.post("/api/chat", json={"message": "hi"}, headers={"X-Session-Token": "bad"}).status_code
        == 401
    )


def test_chat_flow_history_cache_and_reset():
    client, graph = make_client()
    headers = session(client)

    first = client.post("/api/chat", json={"message": "How do I hide my age?"}, headers=headers)
    assert first.status_code == 200
    body = first.json()
    assert body["answer"] == "Open **Settings**." and body["cached"] is False and body["sources"] == []

    same = client.post("/api/chat", json={"message": "how do i hide my age?"}, headers=session(client))
    assert same.json()["cached"] is True and len(graph.calls) == 1  # served from cache, no pipeline run

    client.post("/api/chat", json={"message": "and on android?"}, headers=headers)
    assert [m["role"] for m in graph.calls[-1]["history"]] == ["user", "assistant"]  # server-side history

    assert client.post("/api/chat/reset", headers=headers).status_code == 204
    client.post("/api/chat", json={"message": "a fresh start"}, headers=headers)
    assert graph.calls[-1]["history"] == []


def test_chat_validation():
    client, _ = make_client()
    headers = session(client)
    assert client.post("/api/chat", json={"message": ""}, headers=headers).status_code == 422
    assert client.post("/api/chat", json={"message": "x" * 4001}, headers=headers).status_code == 422
    assert client.post("/api/chat", json={"message": "   "}, headers=headers).status_code == 400
    bad = client.post(
        "/api/chat", json={"message": "see", "image_data": "data:image/png;base64,AAAA"}, headers=headers
    )
    assert bad.status_code == 400


def test_image_is_described_and_passed_on():
    client, graph = make_client()
    png = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 20).decode()
    r = client.post(
        "/api/chat",
        json={"message": "what is wrong here?", "image_data": f"data:image/png;base64,{png}"},
        headers=session(client),
    )
    assert r.status_code == 200
    assert graph.calls[-1]["image_description"] == "A settings screen"


def test_rate_limit_returns_429_with_retry_after():
    client, _ = make_client(per_session=2)
    headers = session(client)
    codes = [
        client.post("/api/chat", json={"message": f"question {i}"}, headers=headers).status_code
        for i in range(4)
    ]
    assert codes == [200, 200, 429, 429]
    limited = client.post("/api/chat", json={"message": "again"}, headers=headers)
    assert int(limited.headers["retry-after"]) >= 1


def test_session_creation_is_rate_limited():
    client, _ = make_client(sessions=2)
    assert [client.post("/api/session").status_code for _ in range(3)] == [200, 200, 429]


def test_api_token_bearer_works_when_configured():
    token = "t" * 30
    client, _ = make_client(api_token=token)
    ok = client.post(
        "/api/chat", json={"message": "hello there friend"}, headers={"Authorization": f"Bearer {token}"}
    )
    assert ok.status_code == 200
    bad = client.post("/api/chat", json={"message": "hello"}, headers={"Authorization": "Bearer nope"})
    assert bad.status_code == 401


def test_voice_endpoints():
    client, _ = make_client()
    headers = session(client)
    t = client.post("/api/transcribe", files={"file": ("v.webm", b"abc", "audio/webm")}, headers=headers)
    assert t.json() == {"text": "hello there"}
    assert (
        client.post(
            "/api/transcribe", files={"file": ("v.txt", b"abc", "text/plain")}, headers=headers
        ).status_code
        == 415
    )

    s = client.post("/api/speak", json={"text": "**Hello.** Open settings. Then privacy."}, headers=headers)
    assert s.status_code == 200 and s.headers["content-type"] == "audio/wav" and s.content[:4] == b"RIFF"
    assert client.post("/api/speak", json={"text": "```code```"}, headers=headers).status_code == 400


def test_production_refuses_weak_config():
    weak = Settings(_env_file=None, app_env="production", session_secret="short", allowed_origins="*")
    problems = weak.production_problems()
    assert any("SESSION_SECRET" in p for p in problems)
    assert any("ALLOWED_ORIGINS" in p for p in problems)
    assert any("GROQ_API_KEY" in p for p in problems)


# ----------------------------------------------------------------- admin dashboard
def admin_headers(client) -> dict:
    r = client.post("/api/admin/login", json={"username": "admin", "password": ADMIN_PASSWORD})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_admin_login_and_protection():
    client, _ = make_client()
    bad = client.post("/api/admin/login", json={"username": "admin", "password": "wrong"})
    assert bad.status_code == 401
    assert client.get("/api/admin/stats").status_code == 401
    assert client.get("/api/admin/stats", headers={"Authorization": "Bearer nope"}).status_code == 401
    visitor = session(client)  # a visitor token must not open the dashboard
    assert (
        client.get(
            "/api/admin/stats", headers={"Authorization": "Bearer " + visitor["X-Session-Token"]}
        ).status_code
        == 401
    )
    assert client.get("/api/admin/stats", headers=admin_headers(client)).status_code == 200


def test_admin_login_is_rate_limited_and_can_be_disabled(monkeypatch):
    monkeypatch.delenv("ADMIN_PASSWORD_HASH", raising=False)
    client, _ = make_client()
    codes = [
        client.post("/api/admin/login", json={"username": "admin", "password": "x"}).status_code
        for _ in range(7)
    ]
    assert codes[:5] == [401] * 5 and codes[5] == 429

    off = Settings(_env_file=None, session_secret="s" * 40)
    assert off.admin_enabled is False


def test_chats_are_logged_and_visible_in_the_dashboard():
    client, _ = make_client()
    headers = session(client)
    client.post("/api/chat", json={"message": "How do I hide my age? mail me a@b.com"}, headers=headers)
    client.post("/api/chat", json={"message": "and on android?"}, headers=headers)

    admin = admin_headers(client)
    stats = client.get("/api/admin/stats?days=7", headers=admin).json()
    assert stats["turns"] == 2 and stats["conversations"] == 1
    assert stats["budget"]["cap"] == 100 and len(stats["per_day"]) == 7

    listing = client.get("/api/admin/conversations", headers=admin).json()
    assert listing["total"] == 1
    conv_id = listing["items"][0]["conv_id"]
    detail = client.get(f"/api/admin/conversations/{conv_id}", headers=admin).json()
    assert [t["question"] for t in detail["turns"]][0] == "How do I hide my age? mail me [email]"
    assert client.get("/api/admin/conversations/not-an-id", headers=admin).status_code == 404

    # "New chat" starts a new conversation
    client.post("/api/chat/reset", headers=headers)
    client.post("/api/chat", json={"message": "a fresh start question"}, headers=headers)
    assert client.get("/api/admin/conversations", headers=admin).json()["total"] == 2
    assert client.get("/api/admin/conversations?outcome=bogus", headers=admin).status_code == 400


def test_document_upload_status_and_delete(monkeypatch):
    from app.ingestion import pdf as pdf_module

    monkeypatch.setattr(
        pdf_module, "read_pages", lambda path: [(1, "Privacy settings explain visibility. " * 8)]
    )
    client, _ = make_client()
    admin = admin_headers(client)

    files = {"file": ("My Guide.pdf", b"%PDF-1.4 fake", "application/pdf")}
    created = client.post("/api/admin/documents", files=files, data={"title": "Guide"}, headers=admin)
    assert created.status_code == 202 and created.json()["status"] == "queued"
    doc_id = created.json()["id"]

    docs = client.get("/api/admin/documents", headers=admin).json()
    assert docs[0]["status"] == "done" and docs[0]["chunks"] > 0  # the background job has run
    assert client.container.vector_store.items

    assert client.delete(f"/api/admin/documents/{doc_id}", headers=admin).status_code == 204
    assert client.container.vector_store.deleted
    assert len(client.container.vector_store.deleted_ids) == docs[0]["chunks"]  # deleted by id too
    assert client.get("/api/admin/documents", headers=admin).json() == []
    assert client.delete(f"/api/admin/documents/{doc_id}", headers=admin).status_code == 404


def test_document_upload_validation():
    client, _ = make_client()
    admin = admin_headers(client)
    not_pdf = {"file": ("x.pdf", b"<html>not a pdf</html>", "application/pdf")}
    assert client.post("/api/admin/documents", files=not_pdf, headers=admin).status_code == 400
    assert client.post("/api/admin/documents", files=not_pdf).status_code == 401

    small, _ = make_client(max_upload_mb=1)
    big = {"file": ("big.pdf", b"%PDF-" + b"0" * 1_100_000, "application/pdf")}
    assert small.post("/api/admin/documents", files=big, headers=admin_headers(small)).status_code == 413

    not_ready, _ = make_client(ready=False)
    ok = {"file": ("a.pdf", b"%PDF-1.4", "application/pdf")}
    assert (
        not_ready.post("/api/admin/documents", files=ok, headers=admin_headers(not_ready)).status_code == 503
    )


def test_chunked_uploads_without_a_length_are_refused():
    client, _ = make_client()

    def body():
        yield b"x" * 10

    r = client.post("/api/chat", content=body(), headers={"Content-Type": "application/json"})
    assert r.status_code == 411


WEB_SOURCE = {
    "source": "website", "url": "https://thehelloq.com/help/privacy", "file": None, "doc_id": None,
    "title": "Privacy", "chunks": 6, "pages": None, "prefix": "web-3fa91c0b22de-",
    "ingested_at": "2026-11-01T10:00:00+00:00",
}  # fmt: skip
FILE_SOURCE = {
    "source": "document", "url": None, "file": "guide.pdf", "doc_id": None,
    "title": "User Guide", "chunks": 40, "pages": 12, "prefix": "doc-aaaaaaaaaaaa-", "ingested_at": None,
}  # fmt: skip


def test_knowledge_lists_website_pages_files_and_uploads(monkeypatch):
    from app.ingestion import pdf as pdf_module

    monkeypatch.setattr(pdf_module, "read_pages", lambda path: [(1, "Privacy settings explain. " * 8)])
    client, _ = make_client()
    admin = admin_headers(client)
    client.container.vector_store.sources = [WEB_SOURCE, FILE_SOURCE]
    files = {"file": ("Upload.pdf", b"%PDF-1.4 fake", "application/pdf")}
    client.post("/api/admin/documents", files=files, data={"title": "Uploaded"}, headers=admin)

    body = client.get("/api/admin/knowledge?limit=20", headers=admin).json()
    assert body["total"] == 3
    assert {r["kind"] for r in body["items"]} == {"website", "file", "upload"}
    assert body["summary"]["website"] == 1 and body["summary"]["file"] == 1 and body["summary"]["upload"] == 1

    only_web = client.get("/api/admin/knowledge?kind=website", headers=admin).json()
    assert [r["location"] for r in only_web["items"]] == ["https://thehelloq.com/help/privacy"]
    assert client.get("/api/admin/knowledge?q=guide", headers=admin).json()["total"] == 1
    assert client.get("/api/admin/knowledge?limit=1&skip=1", headers=admin).json()["items"][0]["key"]
    assert client.get("/api/admin/knowledge?kind=bogus", headers=admin).status_code == 400
    assert client.get("/api/admin/knowledge").status_code == 401


def test_delete_a_website_source():
    client, _ = make_client()
    admin = admin_headers(client)
    client.container.vector_store.sources = [WEB_SOURCE]
    assert client.delete("/api/admin/knowledge/sources/web-3fa91c0b22de-", headers=admin).status_code == 204
    assert client.container.vector_store.deleted == ["web-3fa91c0b22de-"]
    assert client.delete("/api/admin/knowledge/sources/web-ffffffffffff-", headers=admin).status_code == 404
    assert client.delete("/api/admin/knowledge/sources/not-a-prefix", headers=admin).status_code == 404
    assert client.delete("/api/admin/knowledge/sources/web-3fa91c0b22de-").status_code == 401


def test_unanswered_is_paged():
    client, _ = make_client()
    admin = admin_headers(client)
    body = client.get("/api/admin/unanswered?skip=0&limit=5", headers=admin).json()
    assert set(body) == {"total", "items"}
    assert client.get("/api/admin/unanswered?limit=0", headers=admin).status_code == 422
