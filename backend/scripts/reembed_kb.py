"""Re-embed the knowledge base after changing the embedding model.

    python -m scripts.reembed_kb --from kb_chunks

Reads every chunk from the OLD collection (default: kb_chunks, the MiniLM vectors) and writes it to the
collection named by ATLAS_VECTOR_COLLECTION (default: kb_chunks_v2) using the current EMBED_* settings.
The old collection is not touched, so you can roll back by pointing the settings at it again.
"""

from __future__ import annotations

import argparse
import logging

from app.ingestion.pipeline import connect_services
from app.ingestion.reembed import reembed


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--from", dest="source", default="kb_chunks", help="collection to read (default: kb_chunks)"
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    embedder, store, cache = connect_services()
    if args.source == store.collection.name:
        raise SystemExit("--from must be a different collection from ATLAS_VECTOR_COLLECTION.")
    count = reembed(embedder, store, args.source)
    cache.bump_version()  # answers cached with the old vectors must not be served
    print(f"Re-embedded {count} chunks from '{args.source}' into '{store.collection.name}'.")
    print("The new Atlas vector index needs about a minute to build before searches return results.")


if __name__ == "__main__":
    main()
