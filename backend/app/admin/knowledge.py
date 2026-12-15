"""The dashboard's "Knowledge base" table: one list of everything the bot can answer from.

Rows come from two places and are merged here (no database access, so it is easy to test):
  - PDFs uploaded in the dashboard: the ``documents`` records (they have a status and can be deleted)
  - everything else found in the vector store: website pages from the crawler script, and PDFs
    added with the command-line script
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

KINDS = ("website", "upload", "file")
PREFIX_PATTERN = re.compile(r"^(?:web|doc)-[0-9a-f]{12}-$")


def _stamp(value: Any) -> str:
    """Sortable text for a date that may be a datetime, an ISO string or missing."""
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value or "")


def build_rows(documents: list[dict[str, Any]], sources: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []

    for doc in documents:
        rows.append(
            {
                "key": f"upload:{doc['id']}",
                "kind": "upload",
                "id": doc["id"],
                "prefix": None,
                "title": doc.get("title") or doc.get("filename") or "Document",
                "location": doc.get("filename") or "",
                "status": doc.get("status", "failed"),
                "error": doc.get("error") or "",
                "pages": doc.get("pages") or None,
                "chunks": doc.get("chunks") or 0,
                "size_bytes": doc.get("size_bytes"),
                "added": doc.get("uploaded_at"),
            }
        )

    for src in sources:
        if src.get("doc_id"):
            continue  # a dashboard upload: already listed above, with its status
        if src.get("url"):
            kind, location = "website", src["url"]
        elif src.get("file"):
            kind, location = "file", src["file"]
        else:
            continue  # chunks we cannot describe
        rows.append(
            {
                "key": f"{kind}:{src.get('prefix') or location}",
                "kind": kind,
                "id": None,
                "prefix": src.get("prefix"),
                "title": src.get("title") or location,
                "location": location,
                "status": "done",
                "error": "",
                "pages": src.get("pages") or None,
                "chunks": src.get("chunks", 0),
                "size_bytes": None,
                "added": src.get("ingested_at"),
            }
        )

    # Newest first; rows with no date (added before dates were recorded) go last, by name.
    rows.sort(key=lambda r: r["title"].lower())
    rows.sort(key=lambda r: _stamp(r["added"]), reverse=True)
    return rows


def filter_rows(rows: list[dict[str, Any]], kind: str | None, query: str | None) -> list[dict[str, Any]]:
    out = rows
    if kind:
        out = [r for r in out if r["kind"] == kind]
    if query:
        needle = query.lower()
        out = [r for r in out if needle in r["title"].lower() or needle in r["location"].lower()]
    return out


def summarize(rows: list[dict[str, Any]]) -> dict[str, int]:
    counts = {kind: 0 for kind in KINDS}
    for row in rows:
        counts[row["kind"]] += 1
    return {**counts, "chunks": sum(int(r["chunks"] or 0) for r in rows)}
