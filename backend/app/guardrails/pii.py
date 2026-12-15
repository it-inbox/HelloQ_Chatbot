"""Hide secrets and personal numbers in a visitor's message before the model or the history sees it.

Passwords, OTPs, card numbers and ID numbers should never be typed into a support chat; if one
is, it is replaced and the visitor is told not to share them. Emails and phone numbers are
masked quietly. This is a safety net: names and addresses written in prose are not detected.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

SECRET_KINDS = frozenset({"card", "otp", "password", "id"})

_CARD = re.compile(r"(?<![\w])(?:\d[ -]?){13,19}(?![\w])")
_OTP = re.compile(r"(\b(?:otp|verification\s+code|code|pin|cvv)\b[^\d\n]{0,15})\d{3,8}\b", re.IGNORECASE)
_PASSWORD = re.compile(r"(\b(?:password|passcode|pwd)\s*(?:is|was|:|=)\s*)\S+", re.IGNORECASE)
_AADHAAR = re.compile(r"(?<![\w])\d{4}\s\d{4}\s\d{4}(?![\w])")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PHONE = re.compile(r"(?<![\w])\+?\d[\d\s().-]{7,}\d(?![\w])")

NOTICE = (
    "For your safety, please don't share passwords, OTPs, card or ID numbers in this chat. "
    "I've hidden what you sent."
)


@dataclass(frozen=True)
class Redaction:
    text: str
    kinds: frozenset[str]

    @property
    def has_secret(self) -> bool:
        return bool(self.kinds & SECRET_KINDS)


def _luhn(number: str) -> bool:
    digits = [int(d) for d in number if d.isdigit()]
    if not 13 <= len(digits) <= 19:
        return False
    total = 0
    for index, digit in enumerate(reversed(digits)):
        if index % 2:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    return total % 10 == 0


def redact(text: str) -> Redaction:
    kinds: set[str] = set()
    out = text or ""

    def card(match: re.Match[str]) -> str:
        if _luhn(match.group(0)):
            kinds.add("card")
            return "[card number]"
        return match.group(0)

    out = _CARD.sub(card, out)
    out, n = _PASSWORD.subn(r"\1[hidden]", out)
    if n:
        kinds.add("password")
    out, n = _OTP.subn(r"\1[hidden]", out)
    if n:
        kinds.add("otp")
    out, n = _AADHAAR.subn("[ID number]", out)
    if n:
        kinds.add("id")
    out, n = _EMAIL.subn("[email]", out)
    if n:
        kinds.add("email")
    out, n = _PHONE.subn("[phone]", out)
    if n:
        kinds.add("phone")
    return Redaction(out, frozenset(kinds))
