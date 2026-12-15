"""Keep internal knowledge-base text away from visitors.

The HelloQ knowledge base PDF mixes customer-facing help with notes for the team: how to use
the document, rules for the bot, escalation tables and ``[CONFIRM]`` markers for facts nobody
has verified yet. This module finds and removes that material.

- ``is_internal_chunk``: a whole chunk is internal (never indexed for retrieval).
- ``scrub_internal``: remove instruction lines from an otherwise useful chunk.
- ``mark_unverified``: turn ``[CONFIRM ...]`` into ``(UNVERIFIED)`` so the model will not state it as fact.
"""

from __future__ import annotations

import re

_I = re.IGNORECASE
_INTERNAL_CHUNK = [
    re.compile(p, _I)
    for p in (
        r"\bhow\s+to\s+use\s+this\s+document\b",
        r"\bhow\s+i\s+closed\s+the\s+gaps\b",
        r"\bresolve\s+every\s+\[?confirm",
        r"\bexport\s+as\s+markdown\b",
        r"\bP[1-4]\s+(?:critical|high|medium|low)\b",
        r"\bseverity\s+P[1-4]\b.*\bticket\b",
        r"\bticket\s+priority\b",
        r"\bhand\s*-?\s*off\s+to\s+a\s+human\b",
    )
]
_INSTRUCTION_LINE = re.compile(
    r"(?:\b(?:the\s+)?(?:bot|chatbot)\s+(?:must|should|never|always|will|says?)\b"
    r"|^\s*rules\s+the\s+chatbot\b"
    r"|\bescalate\b.*\b(?:human|support|safety\s+team)\b"
    r"|\bseverity\s+P[1-4]\b|\bhand\s*-?\s*off\b|\bcreate\s+a\s+ticket\b)",
    _I,
)
_DOC_REF = re.compile(r"\s*\((?:see\s+)?DOC-\d+[^)]*\)|\bDOC-\d+\b", _I)
_CONFIRM = re.compile(r"\[\s*CONFIRM[^\]]*\]", _I)


def is_internal_chunk(text: str) -> bool:
    return any(pattern.search(text or "") for pattern in _INTERNAL_CHUNK)


def scrub_internal(text: str) -> str:
    kept = [line for line in (text or "").splitlines() if not _INSTRUCTION_LINE.search(line)]
    cleaned = _DOC_REF.sub("", "\n".join(kept))
    return re.sub(r"\n{3,}", "\n\n", cleaned).strip()


def mark_unverified(text: str) -> str:
    return _CONFIRM.sub("(UNVERIFIED)", text or "")


def clean_for_prompt(text: str) -> str:
    """What a passage looks like when shown to the model."""
    return mark_unverified(scrub_internal(text))
