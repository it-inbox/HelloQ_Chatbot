"""Tidy a visitor's wording before it is embedded for search.

Typos such as "probleam" and chat shorthand such as "pls" push a question away from the right
help page in embedding space. Fixing them, and naming the brand, makes retrieval steadier.
"""

from __future__ import annotations

import difflib
import re

from app.agent.prompts import BRAND

_SHORTHAND = {
    "pls": "please", "plz": "please", "ur": "your", "u": "you", "abt": "about", "wat": "what",
    "wht": "what", "cant": "cannot", "dont": "do not", "doesnt": "does not", "ive": "I have",
    "im": "I am", "msg": "message", "msgs": "messages", "app's": "app",
}  # fmt: skip
_VOCAB = [
    "problem",
    "login",
    "account",
    "profile",
    "verification",
    "verify",
    "premium",
    "subscription",
    "password",
    "notification",
    "notifications",
    "delete",
    "deactivate",
    "block",
    "report",
    "match",
    "matches",
    "photo",
    "photos",
    "privacy",
    "settings",
    "message",
    "messages",
    "payment",
    "refund",
    "upgrade",
    "premium",
    "location",
    "explore",
    "spotlight",
    "safety",
    "support",
    "email",
    "phone",
    "number",
    "error",
    "update",
    "install",
    "logout",
]
_TOKEN = re.compile(r"[A-Za-z']+")


def _fix(word: str) -> str:
    lower = word.lower()
    if lower in _SHORTHAND:
        return _SHORTHAND[lower]
    if len(lower) < 6 or lower in _VOCAB:
        return word
    close = difflib.get_close_matches(lower, _VOCAB, n=1, cutoff=0.85)
    return close[0] if close else word


def normalize_query(text: str) -> str:
    fixed = _TOKEN.sub(lambda m: _fix(m.group(0)), text or "")
    fixed = " ".join(fixed.split())
    if fixed and BRAND.lower() not in fixed.lower():
        fixed = f"{fixed} {BRAND}"
    return fixed
