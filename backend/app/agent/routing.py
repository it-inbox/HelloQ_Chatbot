"""Decisions about which path a question takes. Pure functions, easy to test."""

from __future__ import annotations

from collections.abc import Sequence

from app.domain import Passage


def has_evidence(passages: Sequence[Passage], min_evidence_score: float) -> bool:
    """True when the best retrieved passage is strong enough to answer from."""
    return bool(passages) and max(p.score for p in passages) >= min_evidence_score


def select_context(passages: Sequence[Passage], min_context_score: float) -> list[Passage]:
    """Passages worth showing to the model, best first."""
    kept = [p for p in passages if p.score >= min_context_score]
    return sorted(kept, key=lambda p: p.score, reverse=True)


def route_after_input(outcome: str) -> str:
    """Blocked, declined, sensitive and small-talk messages already have their answer."""
    return "end" if outcome in ("blocked", "smalltalk", "off_topic", "sensitive") else "retrieve"


def route_after_retrieval(
    passages: Sequence[Passage],
    min_evidence_score: float,
    web_enabled: bool,
    *,
    followup: bool = False,
    image_app: str = "",
) -> str:
    if has_evidence(passages, min_evidence_score):
        return "answer"
    if followup or image_app == "helloq":
        # "Explain more" and "I have a problem in this step" (with a HelloQ screenshot) still
        # deserve a reply built from the conversation or the screenshot, not the canned no-info one.
        return "answer"
    if image_app:
        return "fallback"  # an unclear screenshot is never answered from web results
    return "web" if web_enabled else "fallback"


def route_after_web(web_result_count: int) -> str:
    return "answer" if web_result_count > 0 else "fallback"
