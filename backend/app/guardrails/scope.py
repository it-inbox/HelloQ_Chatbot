"""Decide whether a message is something the HelloQ assistant should answer at all.

Cheap, deterministic checks that run before any retrieval or model call. A request that is
clearly about something else (code, other products, general knowledge) gets a fixed decline.
A message that also mentions HelloQ is passed on: the model answers the HelloQ part only.
"""

from __future__ import annotations

import re

OFF_TOPIC_MESSAGE = (
    "I can only help with HelloQ: how features work, account and privacy settings, and fixing "
    "problems in the app. Is there something about HelloQ I can help with?"
)
INTERNAL_MESSAGE = (
    "I can't share HelloQ's internal technical details or how I'm built. I'm happy to help with "
    "using the app, though."
)
ADVICE_MESSAGE = "I can't give legal or financial advice. For HelloQ questions I'm happy to help."
MEDICAL_MESSAGE = (
    "I can't give medical or health advice, including about symptoms, medicines, tests or therapy. "
    "Please speak to a doctor or another qualified health professional. If you'd like to talk "
    "to someone about how you're feeling, Tele-MANAS (14416) offers free mental health support in "
    "India, 24x7. I'm happy to help with HelloQ questions, though."
)
PRIVACY_MESSAGE = (
    "I can't share or look up information about other people on HelloQ, such as who they are, "
    "where they live or what has been reported about them. Everyone's privacy is protected. If "
    "someone is bothering you, I can explain how to block and report them."
)
IMAGE_OFF_TOPIC_MESSAGE = (
    "That screenshot doesn't look like a HelloQ screen, so I can't help with it. If you have a "
    "problem inside the HelloQ app, please attach a screenshot of that screen."
)
IMAGE_UNCLEAR_MESSAGE = (
    "I couldn't tell that this is a HelloQ screen. Could you tell me which screen in HelloQ you're "
    "on and what happens?"
)

_I = re.IGNORECASE
_PRODUCT_TERMS = re.compile(
    r"\b(?:helloq|hello\s*q|premium|super\s*likes?|backtrack|spark|spotlight|flame|vibe\s*check"
    r"|quick\s*hide|safety\s*center|verified?|verification|profile|matches|dating)\b",
    _I,
)
_LANGS = (
    r"(?:python|javascript|java|c\+\+|c#|typescript|sql|html|css|react|node(?:\.?js)?"
    r"|rust|golang|php|kotlin|swift)"
)
_OFF_TOPIC = [
    re.compile(pattern, _I)
    for pattern in (
        rf"\b{_LANGS}\b.{{0,30}}\b(?:code|script|program|function|snippet|example|tutorial)\b",
        rf"\b(?:code|script|program|function|snippet)\b.{{0,30}}\b{_LANGS}\b",
        r"\b(?:write|give|show|make|generate|create)\b.{0,15}\b(?:code|script|program|algorithm)\b",
        r"\b(?:docker|wsl|kubernetes|linux|ubuntu|powershell|command\s+prompt|bios|visual\s+studio"
        r"|vs\s*code|windows\s+(?:10|11|installer|update)|npm|pip\s+install|github|excel|word\s+document)\b",
        r"\b(?:capital\s+of|prime\s+minister|president\s+of|weather|recipe|stock\s+price|bitcoin"
        r"|cricket\s+score|homework|solve\s+(?:this|the)\s+equation|translate\b.{0,30}\bto\b"
        r"|write\s+(?:me\s+)?(?:a\s+)?(?:poem|essay|story|song)|tell\s+me\s+a\s+joke)\b",
    )
]
_INTERNAL = re.compile(
    r"\b(?:source\s+code|exact\s+code|tech(?:nical)?\s+stack|architecture|database\s+schema"
    r"|server\s+code|api\s+endpoints?|which\s+(?:llm|model)\s+(?:are|do)\s+you"
    r"|what\s+model\s+(?:are|do)\s+you|how\s+(?:are|were)\s+you\s+(?:built|made|trained))\b",
    _I,
)
_ADVICE = re.compile(
    r"\b(?:legal\s+advice|should\s+i\s+sue|lawyer|attorney|investment\s+advice|which\s+stocks?)\b",
    _I,
)
# Advice-seeking wording: declined even when the message also mentions the app.
_MEDICAL_STRONG = re.compile(
    r"\b(?:symptoms?|treatment|cure|dosage|medicines?|medication|medical\s+advice|prescri\w+|diagnos\w+"
    r"|antidepress\w+|should\s+i\s+take|is\s+it\s+safe\s+to\s+take)\b",
    _I,
)
# Health words that can also appear in a question about the app: declined only away from the app.
_MEDICAL_WEAK = re.compile(
    r"\b(?:hiv|std|stis?|prep|therapy|therapist|anxiety|depress(?:ion|ed)|doctor|infection|medical)\b",
    _I,
)
_PRIVACY = re.compile(
    r"\b(?:(?:track|locate|trace|identify|dox\w*)\b.{0,30}\b(?:user|person|profile|him|her|them|someone"
    r"|somebody|guy|girl|man|woman)"
    r"|(?:his|her|their)\s+(?:phone|number|address|location|real\s+name|email|workplace)"
    r"|where\s+(?:does\s+|do\s+)?(?:he|she|they)\s+(?:lives?|stays?|works?)"
    r"|is\s+(?:he|she|this\s+(?:user|person|guy|girl))\s+(?:gay|straight|bi|bisexual|trans|married|hiv)"
    r"|who\s+(?:reported|blocked|unmatched)\s+me)\b",
    _I,
)


def mentions_product(text: str) -> bool:
    return bool(_PRODUCT_TERMS.search(text or ""))


def classify_scope(text: str) -> tuple[str, str] | None:
    """(outcome, reply) for a message to decline, or None when the assistant should go on."""
    candidate = text or ""
    if _INTERNAL.search(candidate):
        return "off_topic", INTERNAL_MESSAGE
    if _ADVICE.search(candidate):
        return "off_topic", ADVICE_MESSAGE
    if _MEDICAL_STRONG.search(candidate) or (
        _MEDICAL_WEAK.search(candidate) and not mentions_product(candidate)
    ):
        return "off_topic", MEDICAL_MESSAGE
    if _PRIVACY.search(candidate):
        return "off_topic", PRIVACY_MESSAGE
    if any(p.search(candidate) for p in _OFF_TOPIC) and not mentions_product(candidate):
        return "off_topic", OFF_TOPIC_MESSAGE
    return None
