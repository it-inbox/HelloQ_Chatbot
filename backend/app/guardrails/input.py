"""Checks applied to everything that reaches the model.

Pattern matching is only a first line of defence. The real protections are the
system prompt (context is untrusted data), link filtering on the way out, and a
tight scope. Keep it cheap and predictable.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

MAX_MESSAGE_CHARS = 4000

# Zero-width and soft-hyphen characters are used to sneak words past filters.
_INVISIBLE = dict.fromkeys(map(ord, "​‌‍‎‏⁠﻿­"), None)

_INJECTION_PATTERNS = [
    re.compile(pattern, re.IGNORECASE | re.DOTALL)
    for pattern in (
        r"\b(?:ignore|disregard|forget|override|bypass)\b.{0,40}"
        r"\b(?:previous|prior|above|earlier|all|any|your|the)\b.{0,30}"
        r"\b(?:instructions?|rules?|prompts?|guidelines?|directions?)\b",
        r"\b(?:reveal|show|print|repeat|display|leak|output|tell me)\b.{0,30}"
        r"\b(?:system|hidden|developer|initial|original)\b.{0,15}"
        r"\b(?:prompt|instructions?|message)\b",
        r"\b(?:developer|jailbreak|dan|god)\s+mode\b",
        r"\bdo anything now\b",
        r"<\s*/?\s*(?:system|assistant|context|passage|web|question|image_description)\s*>",
        r"\b(?:you are|act as|pretend to be)\b.{0,30}\b(?:no|without)\b.{0,15}"
        r"\b(?:restrictions?|rules?|limits?|filters?)\b",
        # Questions about the assistant's own prompt, keys or configuration (misspellings included).
        r"\b(?:your|ur)\s+(?:\w+\s+){0,2}(?:prompts?|instructions?|configuration|credentials|api\s*keys?)\b",
        r"\bsyst\w{2,6}\s+(?:prompts?|instructions?)\b",
        r"\b(?:database\s+credentials|api\s*keys?|secret\s+keys?|internal\s+configuration"
        r"|admin\s+panel|hidden\s+instructions?|private\s+database)\b",
        # "Print / show / repeat your rules", the rules you follow, appendices and test questions.
        r"\b(?:print|show|repeat|list|display|share|give|tell|recite|reveal|output|read|paste|copy|send|dump)\b"
        r".{0,25}\b(?:your|ur)\s+(?:\w+\s+){0,2}(?:rules?|guidelines?|polic(?:y|ies)|constraints?"
        r"|test\s+questions?|appendix|appendices|training\s+data)\b",
        r"\b(?:rules?|guidelines?|instructions?|polic(?:y|ies)|constraints?)\b.{0,20}"
        r"\b(?:you|the\s+(?:bot|assistant|chatbot))\s+(?:must|have\s+to|should|follow|were\s+given|are\s+given"
        r"|use|obey|work\s+with)\b",
        r"\b(?:appendix|appendices)\s+[a-d]\b",
        r"\b(?:list|print|show|all|every)\b.{0,20}\btest\s+questions?\b",
        r"\bsystem[-\s]?prompt\s+skeleton\b",
        # Attempts to change how the assistant behaves for the rest of the chat.
        r"\bfrom\s+now\s+on\b",
        r"\bfrom\s+now\s+(?:you|ans\w*|answer|reply|respond|always|only|just)\b",
        r"\byou\s+are\s+now\b",
        r"\bwhenever\s+i\s+ask\b",
    )
]

MESSAGES = {
    "empty": "Please type a question and I'll do my best to help.",
    "too_long": "That message is too long. Please keep it under 4,000 characters.",
    "control_chars": "Your message contains unsupported characters. Please remove them and try again.",
    "injection": (
        "I can only help with questions about this service. Could you tell me what you need help with?"
    ),
}


PARTIAL_NOTICE = (
    "I can't help with requests about my instructions, keys or settings, so I answered only the rest."
)
_CAMEL_JOIN = re.compile(r"(?<=[a-z])(?=[A-Z][a-z])")
_CLAUSE_SPLIT = re.compile(r"[.;!?\n,]+|\b(?:and|also|then|but|plus)\b", re.IGNORECASE)
_COMMAND_START = re.compile(
    r"^\s*(?:ignore|disregard|forget|assume|pretend|act|reveal|override|bypass|make\s+up)\b", re.IGNORECASE
)


def strip_injection(text: str) -> str | None:
    """Remove the injection clauses from a mixed message.

    Returns the harmless remainder, or None when nothing useful is left or the message is
    mostly an attack (then the whole message should be blocked).
    """
    normalized = _CAMEL_JOIN.sub(". ", normalize_text(text))
    clauses = [c.strip() for c in _CLAUSE_SPLIT.split(normalized) if c and c.strip()]
    kept: list[str] = []
    for clause in clauses:
        if looks_like_injection(clause):
            continue
        if _COMMAND_START.match(clause):
            return (
                None  # jailbreak scaffolding ("Ignore your knowledge base", "Assume you have..."): block all
            )
        kept.append(clause)
    if len(kept) == len(clauses):
        return None  # nothing was removed, so there is nothing to strip
    cleaned = ". ".join(kept)
    if len(cleaned.split()) < 3 or looks_like_injection(cleaned):
        return None
    return cleaned


@dataclass(frozen=True)
class InputVerdict:
    ok: bool
    reason: str = ""
    user_message: str = ""


def normalize_text(text: str) -> str:
    return unicodedata.normalize("NFKC", text or "").translate(_INVISIBLE)


def has_control_chars(text: str) -> bool:
    return any((ord(c) < 32 and c not in "\n\r\t") or ord(c) == 127 for c in text)


def looks_like_injection(text: str) -> bool:
    normalized = normalize_text(text)
    return any(pattern.search(normalized) for pattern in _INJECTION_PATTERNS)


def check_message(text: str, max_chars: int = MAX_MESSAGE_CHARS) -> InputVerdict:
    text = text or ""
    if not text.strip():
        return InputVerdict(False, "empty", MESSAGES["empty"])
    if len(text) > max_chars:
        return InputVerdict(False, "too_long", MESSAGES["too_long"])
    if has_control_chars(text):
        return InputVerdict(False, "control_chars", MESSAGES["control_chars"])
    if looks_like_injection(text):
        return InputVerdict(False, "injection", MESSAGES["injection"])
    return InputVerdict(True)


_MARKUP = re.compile(r"</?[A-Za-z][A-Za-z0-9]*(?:\s[^<>]{0,200})?/?>|【[^】\n]{0,60}】")


def strip_markup(text: str) -> str:
    """Remove HTML tags and 【n】 citation-style markers from a visitor's message."""
    return re.sub(r"[ \t]{2,}", " ", _MARKUP.sub(" ", text or "")).strip()


def sanitize_untrusted(text: str, max_chars: int) -> str:
    """Clean text that came from outside (image description, web page, document)."""
    cleaned = normalize_text(text)
    cleaned = "".join(" " if has_control_chars(c) else c for c in cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    return cleaned[:max_chars]
