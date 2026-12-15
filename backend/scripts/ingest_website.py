"""Crawl a website and index its pages into the MongoDB Atlas knowledge base.

    python -m scripts.ingest_website                       # crawl SITE_URL from the defaults
    python -m scripts.ingest_website --max-pages 50
    python -m scripts.ingest_website --dry-run             # crawl and chunk, write nothing

Needs: pip install -r requirements-ingest.txt && playwright install chromium
"""

from __future__ import annotations

import argparse
import logging

from app.ingestion.chunking import chunk_text
from app.ingestion.crawler import CrawlConfig, crawl
from app.ingestion.pipeline import Chunk, index_chunks, stable_prefix

DEFAULT_SITE = "https://thehelloq.com/"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--url", default=DEFAULT_SITE, help="start page (default: %(default)s)")
    parser.add_argument("--allow-host", action="append", default=[], help="extra host to crawl")
    parser.add_argument("--max-pages", type=int, default=300)
    parser.add_argument("--delay", type=float, default=0.5, help="seconds between pages")
    parser.add_argument("--dry-run", action="store_true", help="do not embed or upload anything")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    config = CrawlConfig.from_url(
        args.url,
        extra_hosts=tuple(args.allow_host),
        max_pages=args.max_pages,
        delay_seconds=args.delay,
    )

    embedder = store = cache = None
    if not args.dry_run:
        from app.ingestion.pipeline import connect_services

        embedder, store, cache = connect_services()

    pages = chunks_total = 0
    for page in crawl(config):
        chunks = [
            Chunk(
                embed_text=f"{page.title}\n{text}",
                metadata={
                    "source": "website",
                    "url": page.url,
                    "title": page.title,
                    "chunk": number,
                    "text": text,
                },
            )
            for number, text in enumerate(chunk_text(page.text), start=1)
        ]
        if not chunks:
            continue
        pages += 1
        chunks_total += len(chunks)
        if args.dry_run:
            print(f"[dry-run] {page.url}  ({len(chunks)} chunks)  {page.title}")
            continue
        result = index_chunks(embedder, store, stable_prefix("web", page.url), chunks)
        print(f"Indexed {page.url}: {result.upserted} chunks, {result.deleted} stale removed")

    if cache is not None and pages:
        cache.bump_version()  # so cached answers from old content are not served
    print(f"Done: {pages} pages, {chunks_total} chunks{' (dry run)' if args.dry_run else ''}.")
    return 0 if pages else 1


if __name__ == "__main__":
    raise SystemExit(main())
