"""Plain data types shared by every layer. No third-party imports on purpose."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


class EmbeddingUnavailable(RuntimeError):
    """The embedding service could not be reached or refused the request (never contains secrets)."""


@dataclass(frozen=True)
class Passage:
    """One retrieved chunk of knowledge-base text."""

    text: str
    score: float
    source: str = "unknown"  # "website" | "document" | "unknown"
    url: str | None = None
    title: str = ""
    page: int | None = None
    audience: str = "public"  # "internal" chunks are notes for the team and are never shown to visitors


@dataclass(frozen=True)
class WebResult:
    """One result from the optional web-search fallback."""

    title: str
    url: str
    content: str


def source_of(metadata: Mapping[str, Any]) -> str:
    """Work out where a vector came from.

    New vectors carry an explicit ``source``. Vectors written by the first demo
    had none for PDFs, so fall back to the fields they do have.
    """
    declared = metadata.get("source")
    if declared in ("website", "document"):
        return str(declared)
    if metadata.get("page") is not None or metadata.get("file"):
        return "document"
    if metadata.get("url"):
        return "website"
    return "unknown"


def passage_from_match(metadata: Mapping[str, Any] | None, score: float) -> Passage:
    md: Mapping[str, Any] = metadata or {}
    raw_page = md.get("page")
    try:
        page = int(raw_page) if raw_page is not None else None  # older records may store numbers as floats
    except (TypeError, ValueError):
        page = None
    return Passage(
        text=str(md.get("text", "")),
        score=round(float(score), 3),
        source=source_of(md),
        url=(str(md["url"]) if md.get("url") else None),
        title=str(md.get("title") or md.get("file") or ""),
        page=page,
        audience=str(md.get("audience") or "public"),
    )
