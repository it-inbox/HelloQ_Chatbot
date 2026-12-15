"""Optional web-search fallback (Tavily). Off unless WEB_FALLBACK_ENABLED=true."""

from __future__ import annotations

from typing import Any

from app.domain import WebResult


class NullWebSearch:
    enabled = False

    def search(self, query: str) -> list[WebResult]:
        return []


class TavilyWebSearch:
    enabled = True

    def __init__(
        self,
        api_key: str,
        max_results: int = 4,
        include_domains: list[str] | None = None,
    ):
        from tavily import TavilyClient

        self._client = TavilyClient(api_key=api_key)
        self._max_results = max_results
        self._include_domains = include_domains or None

    def search(self, query: str) -> list[WebResult]:
        kwargs: dict[str, Any] = {
            "query": query,
            "search_depth": "basic",
            "max_results": self._max_results,
        }
        if self._include_domains:
            kwargs["include_domains"] = self._include_domains
        data = self._client.search(**kwargs)
        return [
            WebResult(
                title=str(item.get("title", "")),
                url=str(item.get("url", "")),
                content=str(item.get("content", "")),
            )
            for item in data.get("results", [])
            if item.get("url")
        ]
