from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.admin.auth import AdminAuth, hash_password, verify_password
from app.infra.security import SessionTokens
from app.ingestion import pdf as pdf_module
from app.ingestion.pdf import build_pdf_chunks, doc_prefix, ingest_pdf_document
from app.storage.memory import MemoryRepo

SECRET = "x" * 32
FAST = 1000  # PBKDF2 iterations: fast for tests only


# ---------- passwords ----------
def test_password_hash_roundtrip():
    stored = hash_password("correct horse battery", iterations=FAST)
    assert stored.startswith("pbkdf2_sha256$1000$")
    assert verify_password("correct horse battery", stored)
    assert not verify_password("wrong", stored)
    assert hash_password("same", FAST) != hash_password("same", FAST)  # random salt


@pytest.mark.parametrize(
    "bad", ["", "plain", "a$b$c$d", "pbkdf2_sha256$x$AA==$AA==", "pbkdf2_sha256$0$AA==$AA=="]
)
def test_verify_rejects_malformed_hashes(bad):
    assert not verify_password("anything", bad)


# ---------- admin tokens ----------
def make_auth(now=lambda: 1_000.0, ttl=60):
    return AdminAuth("admin", hash_password("long-enough-password", FAST), SECRET, ttl, clock=now)


def test_credentials():
    auth = make_auth()
    assert auth.check_credentials("admin", "long-enough-password")
    assert not auth.check_credentials("admin", "nope")
    assert not auth.check_credentials("root", "long-enough-password")


def test_token_lifecycle():
    clock = [1_000.0]
    auth = make_auth(lambda: clock[0])
    token = auth.issue()
    assert auth.verify(token)
    clock[0] += 61
    assert not auth.verify(token)


def test_tampered_and_foreign_tokens_rejected():
    auth = make_auth()
    token = auth.issue()
    version, exp, sig = token.split(".")
    assert not auth.verify(f"{version}.{int(exp) + 999}.{sig}")
    assert not auth.verify(token[:-2] + "xx")
    assert not auth.verify(None) and not auth.verify("") and not auth.verify("a1.1")
    other = AdminAuth("admin", "x", "y" * 32, 60, clock=lambda: 1_000.0)
    assert not auth.verify(other.issue())


def test_visitor_token_is_not_an_admin_token_and_vice_versa():
    auth = make_auth()
    visitor = SessionTokens(SECRET, 60, clock=lambda: 1_000)
    token, _ = visitor.issue()
    assert not auth.verify(token)
    assert visitor.verify(auth.issue()) is None


# ---------- PDF chunks and ingestion job ----------
PAGES = [
    (1, "HelloQ privacy settings explain who can see your profile. " * 5),
    (2, ""),
    (3, "Blocking a user hides you. " * 10),
]


def test_build_pdf_chunks_metadata():
    chunks = build_pdf_chunks(PAGES, "Guide", "guide.pdf", "doc1")
    assert chunks and all(c.metadata["source"] == "document" for c in chunks)
    assert {c.metadata["page"] for c in chunks} == {1, 3}  # the empty page 2 produced nothing
    first = chunks[0]
    assert first.metadata["file"] == "guide.pdf" and first.metadata["doc_id"] == "doc1"
    assert first.embed_text.startswith("Guide\n")


class FakeEmbedder:
    def embed(self, texts):
        return [[0.1, 0.2]] * len(texts)


class FakeStore:
    def __init__(self):
        self.items, self.deleted = [], []

    def upsert(self, items, batch_size=50):
        self.items = list(items)
        return len(self.items)

    def delete_stale(self, prefix, keep_ids):
        self.deleted.append((prefix, set(keep_ids)))
        return 0


class FakeCache:
    bumped = 0

    def bump_version(self):
        FakeCache.bumped += 1


def run_job(tmp_path: Path, monkeypatch, pages, repo=None):
    repo = repo or MemoryRepo()
    now = datetime(2026, 11, 3, tzinfo=UTC)
    repo.create_document(
        {
            "id": "d1",
            "filename": "g.pdf",
            "title": "G",
            "status": "queued",
            "uploaded_at": now,
            "updated_at": now,
        }
    )
    pdf = tmp_path / "g.pdf"
    pdf.write_bytes(b"%PDF-1.4 fake")
    monkeypatch.setattr(pdf_module, "read_pages", lambda path: pages(path) if callable(pages) else pages)
    store = FakeStore()
    ingest_pdf_document(
        repo=repo, embedder=FakeEmbedder(), store=store, cache=FakeCache(),
        doc_id="d1", path=pdf, title="G", filename="g.pdf",
    )  # fmt: skip
    return repo, store, pdf


def test_job_success(tmp_path, monkeypatch):
    FakeCache.bumped = 0
    repo, store, pdf = run_job(tmp_path, monkeypatch, PAGES)
    doc = repo.get_document("d1")
    assert doc["status"] == "done" and doc["chunks"] == len(store.items) > 0 and doc["pages"] == 3
    assert store.items[0].id.startswith(doc_prefix("d1"))
    assert FakeCache.bumped == 1
    assert not pdf.exists()  # the uploaded file is always removed


def test_job_scanned_pdf_has_a_clear_error(tmp_path, monkeypatch):
    repo, store, pdf = run_job(tmp_path, monkeypatch, [(1, ""), (2, "  ")])
    doc = repo.get_document("d1")
    assert doc["status"] == "failed" and "Scanned" in doc["error"] and not store.items
    assert not pdf.exists()


def test_job_too_many_pages(tmp_path, monkeypatch):
    repo, _, _ = run_job(tmp_path, monkeypatch, [(i, "text " * 40) for i in range(1, 502)])
    assert repo.get_document("d1")["status"] == "failed" and "limit" in repo.get_document("d1")["error"]


def test_job_unexpected_error_hides_internals(tmp_path, monkeypatch):
    def boom(path):
        raise RuntimeError("secret internal detail /srv/x")

    repo, _, pdf = run_job(tmp_path, monkeypatch, boom)
    doc = repo.get_document("d1")
    assert doc["status"] == "failed" and "secret" not in doc["error"]
    assert not pdf.exists()


def test_doc_prefix_is_stable_and_distinct():
    assert doc_prefix("a") == doc_prefix("a") != doc_prefix("b")


def test_job_survives_a_failing_status_update(tmp_path, monkeypatch):
    class FlakyRepo(MemoryRepo):
        def update_document(self, doc_id, **fields):
            if fields.get("status") == "done":
                raise RuntimeError("mongo hiccup")
            super().update_document(doc_id, **fields)

    repo, _, pdf = run_job(tmp_path, monkeypatch, PAGES, repo=FlakyRepo())
    assert not pdf.exists()  # no exception escaped and the temp file is gone
