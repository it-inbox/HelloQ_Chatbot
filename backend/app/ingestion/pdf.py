"""PDF reading and chunking, shared by the CLI script and the dashboard upload."""

from __future__ import annotations

import logging
from pathlib import Path

from app.guardrails.content import is_internal_chunk
from app.ingestion.chunking import chunk_text
from app.ingestion.pipeline import Chunk, index_chunks, stable_prefix

logger = logging.getLogger(__name__)

MAX_PAGES = 500


class DocumentError(Exception):
    """A problem with the uploaded file itself. The message is safe to show to the admin."""


def _set_status(repo, doc_id: str, **fields) -> None:
    try:
        repo.update_document(doc_id, **fields)
    except Exception:
        logger.exception("Could not update the status of document %s", doc_id)


def read_pages(path: Path) -> list[tuple[int, str]]:
    """(page number, text) for every page. Scanned PDFs without a text layer give empty text."""
    try:
        import pymupdf as fitz
    except ImportError:  # older PyMuPDF releases only ship the "fitz" name
        import fitz  # type: ignore[no-redef]

    with fitz.open(path) as document:
        return [(number, page.get_text()) for number, page in enumerate(document, start=1)]


def build_pdf_chunks(
    pages: list[tuple[int, str]], title: str, filename: str, doc_id: str = ""
) -> list[Chunk]:
    chunks: list[Chunk] = []
    for page_number, text in pages:
        for number, piece in enumerate(chunk_text(text), start=1):
            metadata = {
                "source": "document",
                "file": filename,
                "title": title,
                "page": page_number,
                "chunk": number,
                "text": piece,
            }
            if is_internal_chunk(piece):
                metadata["audience"] = "internal"  # indexed and counted, but never retrieved for visitors
            if doc_id:
                metadata["doc_id"] = doc_id
            chunks.append(Chunk(embed_text=f"{title}\n{piece}", metadata=metadata))
    return chunks


def doc_prefix(doc_id: str) -> str:
    """Vector id prefix of an uploaded document (used to index and to delete it)."""
    return stable_prefix("doc", f"upload:{doc_id}")


def ingest_pdf_document(
    *, repo, embedder, store, cache, doc_id: str, path: Path, title: str, filename: str
) -> None:
    """Background job for the dashboard upload. Never raises: the outcome is saved as status."""
    try:
        _set_status(repo, doc_id, status="processing")
        pages = read_pages(path)
        if len(pages) > MAX_PAGES:
            raise DocumentError(f"This PDF has {len(pages)} pages; the limit is {MAX_PAGES}.")
        chunks = build_pdf_chunks(pages, title, filename, doc_id)
        if not chunks:
            raise DocumentError("No readable text found. Scanned PDFs (images only) are not supported.")
        index_chunks(embedder, store, doc_prefix(doc_id), chunks)
        cache.bump_version()
        _set_status(repo, doc_id, status="done", chunks=len(chunks), pages=len(pages), error="")
        logger.info("Indexed document %s: %d chunks from %d pages", doc_id, len(chunks), len(pages))
    except DocumentError as exc:
        _set_status(repo, doc_id, status="failed", error=str(exc))
    except Exception:
        logger.exception("Document ingestion failed (%s)", doc_id)
        _set_status(repo, doc_id, status="failed", error="Could not process this PDF.")
    finally:
        path.unlink(missing_ok=True)
