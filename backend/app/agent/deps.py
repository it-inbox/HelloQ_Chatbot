"""What the pipeline needs from the outside world, as small interfaces.

Nodes depend on these protocols, not on Groq or MongoDB, so they can be tested
with simple fakes and the providers can be swapped in one place.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

from app.domain import Passage, WebResult


@dataclass(frozen=True)
class AgentSettings:
    min_evidence_score: float = 0.42  # best passage must reach this to answer from the KB
    min_context_score: float = 0.30  # passages below this are not shown to the model
    min_support_ratio: float = 0.55  # share of the answer's words that must come from the material
    top_k: int = 5
    history_window: int = 8  # messages sent to the model
    max_context_chars: int = 6000
    allowed_link_hosts: tuple[str, ...] = field(
        default_factory=lambda: ("thehelloq.com", "www.thehelloq.com")
    )


class Retriever(Protocol):
    def search(self, query: str, top_k: int) -> list[Passage]: ...


class WebSearcher(Protocol):
    @property
    def enabled(self) -> bool: ...

    def search(self, query: str) -> list[WebResult]: ...


class ChatModel(Protocol):
    def complete(self, system: str, messages: list[dict[str, str]]) -> str: ...


class Budget(Protocol):
    def consume(self) -> bool: ...


class VideoRecommender(Protocol):
    def recommend(self, question: str, answer: str = "") -> dict[str, Any] | None: ...


class Rails(Protocol):
    """Optional extra guardrails (NeMo Guardrails). Never raises; failures come back as ``skipped``."""

    def check_input(self, text: str) -> Any: ...

    def check_output(self, question: str, answer: str) -> Any: ...


@dataclass
class AgentDeps:
    retriever: Retriever
    web: WebSearcher
    llm: ChatModel
    budget: Budget
    videos: VideoRecommender
    rails: Rails | None = None
    settings: AgentSettings = field(default_factory=AgentSettings)
