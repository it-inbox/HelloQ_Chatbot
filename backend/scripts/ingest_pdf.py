"""Index a PDF into the MongoDB Atlas knowledge base, page by page.

    python -m scripts.ingest_pdf data/user-guide.pdf --title "HelloQ User Guide"

Only index documents you have the right to use. Scanned PDFs without a text layer
produce nothing (there is no OCR).
Needs: pip install -r requirements-ingest.txt
"""

from __future__ import annotations

import argparse
from pathlib import Path

from app.ingestion.pdf import build_pdf_chunks, read_pages
from app.ingestion.pipeline import index_chunks, stable_prefix


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("pdf", type=Path, help="path to the PDF file")
    parser.add_argument("--title", help="display title (default: the file name)")
    parser.add_argument("--dry-run", action="store_true", help="do not embed or upload anything")
    args = parser.parse_args(argv)

    if not args.pdf.is_file():
        raise SystemExit(f"PDF not found: {args.pdf}")
    title = args.title or args.pdf.stem

    chunks = build_pdf_chunks(read_pages(args.pdf), title, args.pdf.name)
    if not chunks:
        raise SystemExit("No extractable text found (is this a scanned PDF?).")

    print(f"{args.pdf.name}: {len(chunks)} chunks")
    if args.dry_run:
        return 0

    from app.ingestion.pipeline import connect_services

    embedder, store, cache = connect_services()
    result = index_chunks(embedder, store, stable_prefix("doc", args.pdf.name), chunks)
    cache.bump_version()
    print(f"Indexed {result.upserted} chunks, {result.deleted} stale removed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
