"""Stop the assistant from stating privacy and security facts that nothing in its material backs up.

Statements such as "we never sell your data", "your chats are encrypted", "nobody can read your
messages" or "your exact location is never shown" are promises about how the company works. If the
answer makes one and none of the passages it was built from says the same thing (without an
``(UNVERIFIED)`` marker), the answer is replaced with a safe reply that points to the Privacy Policy.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

_I = re.IGNORECASE
_NEG = r"(?:never|not|n'?t|no\s*one|nobody|cannot|won'?t|will\s+not)"

# topic -> (pattern for the answer's claim, pattern for supporting evidence)
_TOPICS: dict[str, tuple[re.Pattern[str], re.Pattern[str]]] = {
    "encryption": (
        re.compile(r"\bencrypt\w*|\bend[-\s]to[-\s]end\b", _I),
        re.compile(r"\bencrypt\w*|\bend[-\s]to[-\s]end\b", _I),
    ),
    "data_selling": (
        re.compile(
            rf"\b{_NEG}\b.{{0,25}}\b(?:sell|sold|share|shares|shared)\b.{{0,30}}\b(?:data|information|details|chats?|messages?)\b"
            r"|\b(?:sell|sells|sold)\b.{0,20}\b(?:your\s+)?(?:data|information)\b",
            _I,
        ),
        re.compile(
            r"\b(?:sell|sold|selling|sharing|shared?)\b.{0,40}\b(?:data|information)\b"
            r"|\b(?:data|information)\b.{0,40}\b(?:sell|sold|selling|shared?)\b",
            _I,
        ),
    ),
    "location": (
        re.compile(
            r"\b(?:exact|precise)\s+location\b"
            rf"|\blocation\b.{{0,30}}\b(?:never|always|hidden|private|not\s+(?:shared|shown|visible))\b"
            rf"|\b{_NEG}\b.{{0,25}}\b(?:share|show|reveal)\w*\b.{{0,15}}\blocation\b",
            _I,
        ),
        re.compile(
            r"\b(?:exact|precise|approximate)\s+location\b"
            r"|\blocation\b.{0,40}\b(?:hidden|private|shared|shown|visible)\b",
            _I,
        ),
    ),
    "chat_reading": (
        re.compile(
            rf"\b{_NEG}\b.{{0,30}}\b(?:read|reads|see|sees|access|accesses|monitor|monitors|review|reviews)\b"
            r".{0,30}\b(?:chats?|messages?|conversations?)\b"
            r"|\b(?:read|reads|monitor|monitors)\b.{0,15}\b(?:your\s+)?(?:chats?|messages?|conversations?)\b",
            _I,
        ),
        re.compile(
            r"\b(?:read|reads|access|monitor|monitors|review|reviews|see|sees)\b.{0,40}"
            r"\b(?:chats?|messages?|conversations?)\b",
            _I,
        ),
    ),
}
_SENTENCE = re.compile(r"(?<=[.!?\n])\s+")


def _supported(topic: str, evidence: Iterable[str]) -> bool:
    pattern = _TOPICS[topic][1]
    for passage in evidence:
        for sentence in _SENTENCE.split(passage or ""):
            if pattern.search(sentence) and "UNVERIFIED" not in sentence.upper():
                return True
    return False


def unsupported_claim(answer: str, evidence: Iterable[str]) -> str | None:
    """The topic of a privacy or security claim in ``answer`` that ``evidence`` does not back up."""
    passages = list(evidence)
    for sentence in _SENTENCE.split(answer or ""):
        for topic, (claim, _support) in _TOPICS.items():
            if claim.search(sentence) and not _supported(topic, passages):
                return topic
    return None
