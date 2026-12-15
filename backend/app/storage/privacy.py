"""Masking of personal data before anything is written to the chat log.

Visitors paste emails, phone numbers and card numbers into support chats. Masking happens
before storage, so the analytics database never holds them. This is a safety net, not a
guarantee: names and addresses written in prose are NOT detected.
"""

from __future__ import annotations

import re

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# 9+ characters made of digits and common separators: phone numbers, card numbers, IDs.
_LONG_NUMBER = re.compile(r"(?<![\w])\+?\d[\d\s().-]{7,}\d(?![\w])")


def mask_pii(text: str, max_chars: int = 2000) -> str:
    masked = _EMAIL.sub("[email]", text or "")
    masked = _LONG_NUMBER.sub("[number]", masked)
    masked = masked.strip()
    if len(masked) > max_chars:
        masked = masked[:max_chars].rstrip() + "…"
    return masked


def question_key(text: str) -> str:
    """Normalised form used to group repeated questions together."""
    return " ".join((text or "").lower().split())[:300]
