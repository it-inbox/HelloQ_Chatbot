"""Turn the pipeline's final state into the source list shown under an answer."""

from __future__ import annotations

from typing import Any

from app.agent.routing import select_context
from app.agent.state import State


def build_sources(state: State, min_context_score: float, limit: int = 5) -> list[dict[str, Any]]:
    """Only answers that used material get sources; canned replies get none."""
    outcome = state.get("outcome", "")
    sources: list[dict[str, Any]] = []
    seen: set[Any] = set()

    if outcome == "answered":
        cited = state.get("cited") or select_context(state.get("passages", []), min_context_score)
        for passage in cited:
            key = passage.url or (passage.title, passage.page)
            if key in seen:
                continue
            seen.add(key)
            kind = "website" if (passage.source == "website" or passage.url) else "document"
            sources.append(
                {
                    "type": kind,
                    "title": passage.title,
                    "url": passage.url,
                    "page": passage.page,
                }
            )
    elif outcome == "web_answered":
        for result in state.get("web_results", []):
            if result.url in seen:
                continue
            seen.add(result.url)
            sources.append({"type": "web", "title": result.title, "url": result.url, "page": None})

    return sources[:limit]
