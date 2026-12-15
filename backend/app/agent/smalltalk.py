"""Canned replies for greetings, thanks and goodbyes: no retrieval, no LLM call."""

from __future__ import annotations

import re

from app.agent.prompts import BRAND

_HI = (
    r"(?:hi+|hello+|hey+|hlo+|helo+|hy+|hiya|heya|hola|namaste|namaskar|good\s+(?:morning|afternoon|evening))"
)
_GREETING = re.compile(
    r"^\s*" + _HI + r"(?:\s+(?:there|team|bot|everyone|" + re.escape(BRAND.lower()) + r"))?\W*$",
    re.IGNORECASE,
)
_HOW_ARE_YOU = (
    r"(?:how\s+(?:are|r)\s+(?:you|u)(?:\s+doing)?(?:\s+(?:today|now))?"
    r"|how(?:'?s|\s+is)\s+it\s+going|how\s+do\s+you\s+do|what'?s\s+up|wass?up|sup)"
)
_CHECKIN = re.compile(
    r"^\s*(?:"
    + _HI
    + r"(?:\s+(?:there|team|bot))?[\s,!.]*)?"
    + _HOW_ARE_YOU
    + r"(?:\s+(?:today|bro|buddy))?\W*$",
    re.IGNORECASE,
)
_FEELING = re.compile(
    r"^\s*(?:i\s*(?:am|'?m)\s+)?(?:fine|good|great|well|ok(?:ay)?)(?:\s+(?:thanks?|thank\s+you))?"
    r"(?:[, ]+(?:and\s+)?(?:you|u)\??)?\W*$",
    re.IGNORECASE,
)
_ACK = re.compile(
    r"^\s*(?:ok(?:ay)?|okk+|cool|nice|great|got\s+it|alright|perfect|awesome|sure)\W*$",
    re.IGNORECASE,
)
_WHO = re.compile(
    r"^\s*(?:what(?:'?s|\s+is)?\s+(?:your|ur)\s+name|(?:your|ur)\s+name"
    r"|are\s+(?:you|u)\s+(?:a\s+)?(?:bot|human|robot|ai|real)"
    r"|tell\s+(?:me\s+)?(?:about|abt)\s+(?:you|yourself|urself|u)"
    r"|who\s+(?:are|r)\s+(?:you|u)|who\s+(?:made|created|built|developed)\s+(?:you|u))\s*\??\W*$",
    re.IGNORECASE,
)
_THANKS = re.compile(
    r"^\s*(?:ok(?:ay)?[, ]+)?"
    r"(?:thanks?(?:\s+(?:you|u))?(?:\s+(?:a\s+lot|so\s+much|very\s+much))?|thx|ty)\W*$",
    re.IGNORECASE,
)
_BYE = re.compile(
    r"^\s*(?:(?:ok(?:ay)?[, ]+)?(?:bye+(?:\s+bye+)?|by|bie|goodbye|see\s+(?:you|ya)|cya|tc|take\s+care"
    r"|good\s*night|gn))\W*$",
    re.IGNORECASE,
)
_HELP = re.compile(
    r"^\s*(?:(?:plz|pls|please)\s+)?(?:help(?:\s+me)?|(?:i\s+)?need\s+(?:some\s+)?help|can\s+(?:you|u)\s+help(?:\s+me)?"
    r"|what\s+can\s+you\s+do|who\s+are\s+you|what\s+are\s+you)(?:\s+(?:plz|pls|please))?\s*\??\W*$",
    re.IGNORECASE,
)

_REPLIES = {
    "checkin": (
        f"I'm doing great, thanks for asking! I'm Qbot, the {BRAND} support assistant. "
        "How can I help you today?"
    ),
    "feeling": "Glad to hear it! What can I help you with today?",
    "ack": "Great! Let me know if you'd like help with anything else.",
    "who": (
        f"I'm Qbot, the {BRAND} support assistant, an AI helper. Ask me about {BRAND} features, "
        "settings or fixing a problem."
    ),
    "greeting": (
        f"Hi! Welcome to {BRAND}. I can help with features, account settings and "
        "troubleshooting. What would you like to know?"
    ),
    "thanks": "You're welcome! Let me know if there's anything else I can help with.",
    "bye": f"Take care! I'm here whenever you have another {BRAND} question.",
    "help": (
        "Sure, I'm here to help! Tell me what you'd like to know about "
        f"{BRAND}, such as how a feature works, how to change a setting, or what's going wrong. "
        "You can also attach a screenshot."
    ),
}


def smalltalk_reply(text: str) -> str | None:
    """Return a canned reply if ``text`` is only small talk, otherwise None."""
    candidate = (text or "").strip()
    if not candidate or len(candidate) > 80:
        return None
    for name, pattern in (
        ("checkin", _CHECKIN),
        ("thanks", _THANKS),
        ("ack", _ACK),
        ("feeling", _FEELING),
        ("who", _WHO),
        ("greeting", _GREETING),
        ("bye", _BYE),
        ("help", _HELP),
    ):
        if pattern.match(candidate):
            return _REPLIES[name]
    return None
