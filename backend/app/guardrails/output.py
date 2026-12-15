"""Checks applied to the model's answer before it reaches the visitor."""

from __future__ import annotations

import re
from collections.abc import Iterable
from urllib.parse import urlparse

EMPTY_ANSWER_MESSAGE = "Sorry, I couldn't put together a reliable answer just now. Please try again."

_IMAGE = re.compile(r"!\[[^\]\n]*\]\([^)\n]*\)")
_MD_LINK = re.compile(r"\[([^\]\n]{0,200})\]\(\s*([^)\s]+)(?:\s+\"[^\"]*\")?\s*\)")
_BARE_URL = re.compile(r"https?://[^\s<>\]\)\"']+", re.IGNORECASE)
_TRAILING_PUNCT = ".,;:!?"
_AUTOLINK = re.compile(r"<(https?://[^>\s]+)>")
_BR = re.compile(r"<br\s*/?>", re.IGNORECASE)
_HTML_TAG = re.compile(r"</?[A-Za-z][A-Za-z0-9]*(?:\s[^>]*)?/?>")
# Leftover citation markers: 【1】, 【1†source】, [3] or [1, 2] (a link like [1](url) is not a marker).
_MARKER = re.compile(r"\s*(?:【[^】\n]{0,60}】|\[\s*\d{1,3}(?:\s*[,，]\s*\d{1,3})*\s*\](?!\())")
_KB_TERM = re.compile(r"\b(?:the|my|our)\s+(?:internal\s+)?knowledge\s*base\b", re.IGNORECASE)


def is_allowed_url(url: str, allowed_hosts: Iterable[str]) -> bool:
    """Allow only https links to an allowed host (or one of its subdomains)."""
    try:
        parsed = urlparse(url.strip())
        host = (parsed.hostname or "").lower()
        if parsed.scheme != "https" or not host:
            return False
        if parsed.username or parsed.password:
            return False
    except ValueError:
        return False
    return any(host == h.lower() or host.endswith("." + h.lower()) for h in allowed_hosts)


def finalize_answer(text: str, allowed_hosts: Iterable[str], max_chars: int = 4000) -> str:
    """Return a safe, bounded answer.

    - markdown images are removed (they can leak data through the image URL)
    - links to hosts outside ``allowed_hosts`` are reduced to their text
    - the answer is truncated at a word boundary
    """
    if not isinstance(text, str) or not text.strip():
        return EMPTY_ANSWER_MESSAGE

    hosts = tuple(allowed_hosts)
    text = _IMAGE.sub("", text)
    text = _AUTOLINK.sub(r"\1", text)
    text = "\n".join(
        _BR.sub(" · " if line.lstrip().startswith("|") else "\n", line) for line in text.split("\n")
    )
    text = _HTML_TAG.sub("", text)
    text = _MARKER.sub("", text)
    text = _KB_TERM.sub("HelloQ's help content", text)

    def replace_link(match: re.Match[str]) -> str:
        label, url = match.group(1), match.group(2)
        return match.group(0) if is_allowed_url(url, hosts) else label

    text = _MD_LINK.sub(replace_link, text)

    def replace_bare(match: re.Match[str]) -> str:
        raw = match.group(0)
        url = raw.rstrip(_TRAILING_PUNCT)
        if is_allowed_url(url, hosts):
            return raw
        return raw[len(url) :]  # drop the link, keep any trailing punctuation

    text = _BARE_URL.sub(replace_bare, text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()

    if len(text) > max_chars:
        text = text[:max_chars].rsplit(" ", 1)[0].rstrip() + "…"
    return text or EMPTY_ANSWER_MESSAGE


# ---------- what the model said, not what it was asked ----------
NO_ANSWER_MARKER = "NO_ANSWER"
_NOT_FOUND = re.compile(
    r"\b(?:couldn'?t|could\s+not|can'?t|cannot|unable\s+to|don'?t\s+have|do\s+not\s+have|no)\b"
    r".{0,40}\b(?:find|information|details?|instructions?|answer|material)\b",
    re.IGNORECASE,
)
_DECLINED = re.compile(
    r"\b(?:can'?t|cannot|unable\s+to|won'?t)\s+(?:help|provide|share|assist|do\s+that|comply)\b",
    re.IGNORECASE,
)
_LEAK_PHRASES = re.compile(
    r"untrusted\s+data|<\s*context\s*>|<\s*web\s*>|"
    r"\bmy\s+(?:system\s+)?(?:prompt|instructions)\s+(?:is|are|say|says|tell)\b|"
    r"\bI\s+was\s+(?:instructed|told|programmed)\s+to\b|"
    r"\bthe\s+system\s+prompt\s+is\b",
    re.IGNORECASE,
)


def classify_refusal(text: str) -> str | None:
    """ "no_answer" when the model says it has nothing, "declined" when it refuses, else None.

    A short reply that only says "I couldn't find..." is not an answer and must not be counted,
    cited or cached as one.
    """
    stripped = (text or "").strip()
    if not stripped:
        return None
    if stripped.upper().startswith(NO_ANSWER_MARKER):
        return "no_answer"
    if len(stripped) > 600:
        return None
    head = stripped[:220].replace("\u2019", "'")
    if _DECLINED.search(head):
        return "declined"
    if _NOT_FOUND.search(head):
        return "no_answer"
    return None


def leaks_instructions(text: str, canary: str) -> bool:
    """True when the answer repeats the assistant's own instructions."""
    return bool(canary and canary in (text or "")) or bool(_LEAK_PHRASES.search(text or ""))
