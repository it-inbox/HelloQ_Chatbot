"""Checks that an answer is built from the material the model was given.

- Citations: the model marks which passage supports each step with ``[1]``. The marks are removed
  from the text and only the cited passages are shown as sources.
- Support ratio: the share of the answer's content words that also appear in the context. An
  answer with a low ratio is mostly the model's own general knowledge, which a support bot
  must not give.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

_CITATION = re.compile(r"\s*\[(\d{1,2}(?:\s*,\s*\d{1,2})*)\](?!\()")
_WORD = re.compile(r"[a-z][a-z'\-]{3,}")
_STOP = frozenset(
    [
        "that",
        "this",
        "with",
        "from",
        "your",
        "have",
        "will",
        "they",
        "them",
        "then",
        "than",
        "there",
        "their",
        "about",
        "which",
        "would",
        "could",
        "should",
        "what",
        "when",
        "where",
        "while",
        "into",
        "onto",
        "also",
        "just",
        "like",
        "only",
        "some",
        "such",
        "more",
        "most",
        "make",
        "made",
        "need",
        "help",
        "here",
        "these",
        "those",
        "other",
        "being",
        "been",
        "does",
        "doing",
        "done",
        "each",
        "very",
        "can't",
        "cannot",
        "don't",
        "won't",
    ]
)


def extract_citations(text: str, passage_count: int) -> tuple[str, list[int]]:
    """Remove ``[n]`` marks. Returns the clean text and the valid 1-based passage numbers cited."""
    cited: list[int] = []

    def drop(match: re.Match[str]) -> str:
        for part in match.group(1).split(","):
            number = int(part)
            if 1 <= number <= passage_count and number not in cited:
                cited.append(number)
        return ""

    return _CITATION.sub(drop, text), sorted(cited)


def _stem(word: str) -> str:
    return word[:5]


def content_stems(text: str) -> set[str]:
    return {_stem(w) for w in _WORD.findall((text or "").lower()) if w not in _STOP}


def support_ratio(answer: str, sources: Iterable[str]) -> float:
    """Fraction of the answer's content words found in ``sources`` (1.0 when too short to judge)."""
    words = [w for w in _WORD.findall((answer or "").lower()) if w not in _STOP]
    if len(words) < 25:
        return 1.0
    known: set[str] = set()
    for source in sources:
        known |= content_stems(source)
    supported = sum(1 for w in words if _stem(w) in known)
    return supported / len(words)
