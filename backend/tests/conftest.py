from __future__ import annotations

from dataclasses import dataclass, field

import pytest

from app.agent.deps import AgentDeps, AgentSettings
from app.domain import Passage, WebResult


class FakeRetriever:
    def __init__(self, passages: list[Passage] | None = None):
        self.passages = passages or []
        self.queries: list[str] = []

    def search(self, query: str, top_k: int) -> list[Passage]:
        self.queries.append(query)
        return self.passages[:top_k]


class FakeWeb:
    def __init__(self, results: list[WebResult] | None = None, enabled: bool = False):
        self.results = results or []
        self.enabled = enabled

    def search(self, query: str) -> list[WebResult]:
        return self.results


@dataclass
class FakeLLM:
    reply: str = "Open Settings, then Privacy."
    calls: list[tuple[str, list[dict[str, str]]]] = field(default_factory=list)

    def complete(self, system: str, messages: list[dict[str, str]]) -> str:
        self.calls.append((system, messages))
        return self.reply


class FakeBudget:
    def __init__(self, allow: bool = True):
        self.allow = allow
        self.used = 0

    def consume(self) -> bool:
        self.used += 1
        return self.allow


class FakeVideos:
    def recommend(self, question: str, answer: str = ""):
        return {"id": "v", "title": "T", "url": "https://youtu.be/3qPbNs_jVpA", "video_id": "3qPbNs_jVpA"}


def passage(score: float = 0.8, text: str = "Go to Settings > Privacy.", **kw) -> Passage:
    return Passage(
        text=text,
        score=score,
        source=kw.pop("source", "website"),
        url=kw.pop("url", "https://thehelloq.com/help/privacy"),
        title=kw.pop("title", "Privacy"),
        **kw,
    )


@pytest.fixture
def make_deps():
    def build(passages=None, web=None, llm=None, budget=None) -> AgentDeps:
        return AgentDeps(
            retriever=FakeRetriever(passages),
            web=web or FakeWeb(),
            llm=llm or FakeLLM(),
            budget=budget or FakeBudget(),
            videos=FakeVideos(),
            settings=AgentSettings(),
        )

    return build
