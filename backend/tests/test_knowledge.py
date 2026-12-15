from datetime import UTC, datetime

from app.admin.knowledge import PREFIX_PATTERN, build_rows, filter_rows, summarize

UPLOAD = {
    "id": "d1", "filename": "g.pdf", "title": "Guide", "status": "done", "pages": 3, "chunks": 9,
    "size_bytes": 1000, "uploaded_at": datetime(2026, 11, 3, tzinfo=UTC),
}  # fmt: skip
WEB = {
    "source": "website", "url": "https://x.io/a", "file": None, "doc_id": None, "title": "Alpha",
    "chunks": 4, "pages": None, "prefix": "web-aaaaaaaaaaaa-", "ingested_at": "2026-11-04T08:00:00+00:00",
}  # fmt: skip
OLD_WEB = {
    **WEB,
    "url": "https://x.io/b",
    "title": "Beta",
    "prefix": "web-bbbbbbbbbbbb-",
    "ingested_at": None,
}
CLI_PDF = {
    "source": "document", "url": None, "file": "manual.pdf", "doc_id": None, "title": "Manual",
    "chunks": 20, "pages": 8, "prefix": "doc-cccccccccccc-", "ingested_at": "2026-11-01T08:00:00+00:00",
}  # fmt: skip
UPLOADED_CHUNKS = {
    **CLI_PDF,
    "doc_id": "d1",
    "file": "g.pdf",
    "title": "Guide",
    "prefix": "doc-dddddddddddd-",
}


def test_merges_uploads_website_pages_and_files():
    rows = build_rows([UPLOAD], [WEB, OLD_WEB, CLI_PDF, UPLOADED_CHUNKS])
    assert sorted(r["kind"] for r in rows) == ["file", "upload", "website", "website"]
    assert len(rows) == 4  # the uploaded document's chunks are not listed a second time
    upload = next(r for r in rows if r["kind"] == "upload")
    assert upload["id"] == "d1" and upload["status"] == "done" and upload["chunks"] == 9
    assert next(r for r in rows if r["kind"] == "file")["pages"] == 8


def test_newest_first_and_undated_last():
    rows = build_rows([UPLOAD], [WEB, OLD_WEB, CLI_PDF])
    assert [r["title"] for r in rows] == ["Alpha", "Guide", "Manual", "Beta"]  # 4 Nov, 3 Nov, 1 Nov, no date


def test_ignores_chunks_it_cannot_describe():
    assert build_rows([], [{"source": None, "url": None, "file": None, "doc_id": None, "chunks": 3}]) == []


def test_filter_and_summary():
    rows = build_rows([UPLOAD], [WEB, OLD_WEB, CLI_PDF])
    assert [r["title"] for r in filter_rows(rows, "website", None)] == ["Alpha", "Beta"]
    assert [r["title"] for r in filter_rows(rows, None, "X.IO/B")] == [
        "Beta"
    ]  # matches the address, any case
    assert [r["title"] for r in filter_rows(rows, "file", "guide")] == []
    assert summarize(rows) == {"website": 2, "upload": 1, "file": 1, "chunks": 9 + 4 + 4 + 20}


def test_prefix_pattern_only_accepts_our_ids():
    assert PREFIX_PATTERN.fullmatch("web-3fa91c0b22de-")
    assert PREFIX_PATTERN.fullmatch("doc-3fa91c0b22de-")
    for bad in (
        "web-3fa91c0b22de",
        "web-3FA91C0B22DE-",
        "x-3fa91c0b22de-",
        "web-3fa-",
        ".*",
        "web-3fa91c0b22de-0001",
    ):
        assert not PREFIX_PATTERN.fullmatch(bad)
