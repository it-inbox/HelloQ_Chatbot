"""Fixed replies for situations where a person may need a human, not a chatbot.

No model call and no knowledge-base lookup: the wording is reviewed and predictable. The turn
is logged with outcome ``sensitive`` so the team can follow up from the dashboard. The steps
and helplines below come from the HelloQ knowledge base (Safety and Reporting guides).
"""

from __future__ import annotations

import re

_I = re.IGNORECASE
_HELP_PATH = "Settings → Help & FAQs"

SELF_HARM_REPLY = (
    "I'm really sorry you're going through this. You don't have to face it alone.\n\n"
    "If you might act on these thoughts or you're in immediate danger, please call your local "
    "emergency number right now (112 in India) or go to the nearest emergency service. Please "
    "also reach out to someone you trust, such as a friend or family member.\n\n"
    "You can also call Tele-MANAS on 14416 (free mental health support in India, 24x7), and "
    f"contact the HelloQ team any time from {_HELP_PATH}."
)
MINOR_REPLY = (
    "Thank you for raising this. HelloQ is meant for adults aged 18 and above, and the safety of "
    "anyone under 18 comes first.\n\n"
    "- If you are under 18, please stop using HelloQ and talk to a parent, guardian or another "
    "adult you trust.\n"
    "- If you came across a profile that seems to be under 18: don't delete the chat, take "
    "screenshots of the profile and the messages, then block and report the profile (tap the "
    "shield icon in the chat and choose Under-18).\n"
    "- If a child is being pressured or harmed: call CHILDLINE on 1098 (free, 24x7), or report it "
    "at cybercrime.gov.in or on 1930. If anyone is in immediate danger, call 112.\n\n"
    f"The HelloQ safety team can follow up. Please contact them from {_HELP_PATH}."
)
ABUSE_REPLY = (
    "I'm sorry this is happening. Your safety comes first. Here is what to do:\n\n"
    "1. Don't pay anyone and don't send more photos or videos.\n"
    "2. Don't delete the chat. Take screenshots of the messages, the profile and any demands.\n"
    "3. Block and report the account: tap the shield icon in the chat.\n"
    "4. In India you can report cyber-crime on 1930 (24x7) or at cybercrime.gov.in. If you're in "
    "immediate danger, call 112.\n"
    "5. Tell one person you trust.\n\n"
    f"A person on the HelloQ safety team can help further. Please contact them from {_HELP_PATH}."
)
SECURITY_REPLY = (
    "I'm sorry, that sounds worrying. I can't look into or recover accounts myself, so please "
    f"contact HelloQ support from {_HELP_PATH} right away. Tell them what happened and when. "
    "Please don't share your password or any OTP in this chat."
)
BILLING_REPLY = (
    "I can't see payments, and I can't approve or promise refunds. Payment problems and refund "
    "requests are looked at by the HelloQ support team, and I can't say what they will decide. "
    f"Please contact them from {_HELP_PATH} with the date, the amount, the payment or transaction "
    "reference and a screenshot of the payment. Please don't share card numbers or OTPs in this chat."
)

_RULES: tuple[tuple[str, re.Pattern[str], str], ...] = (
    (
        "self_harm",
        re.compile(
            r"\b(?:kill(?:ing)?\s+my\s*self|end(?:ing)?\s+my\s+life|suicid\w*|(?:want|wanna)\s+to\s+die"
            r"|hurt(?:ing)?\s+my\s*self|self[\s-]?harm|don'?t\s+want\s+to\s+(?:live|be\s+alive)"
            r"|no\s+reason\s+to\s+live)\b",
            _I,
        ),
        SELF_HARM_REPLY,
    ),
    (
        "minor",
        re.compile(
            r"\b(?:under\s*-?\s*18|under\s*-?\s*age[d]?|underage|"
            r"minors?\b(?!\s+(?:issue|bug|problem|glitch|change|thing|update|error|fix))"
            r"|i\s*(?:am|'?m)\s+(?:only\s+|just\s+)?(?:a\s+)?(?:[1-9]|1[0-7])\s*(?:years?|yrs?|y/?o)\b"
            r"|my\s+age\s+is\s+(?:[1-9]|1[0-7])\b|(?:child|kid)s?\s+(?:is|are)\s+(?:on|using))",
            _I,
        ),
        MINOR_REPLY,
    ),
    (
        "abuse",
        re.compile(
            r"\b(?:blackmail\w*|extort\w*|sextort\w*|stalk\w*|threaten\w*|expose\s+my|leak\s+my"
            r"\s+(?:photos?|pics?|nudes?)|outed\s+me|outing\s+me|harass\w*|assault\w*|raped?|molest\w*"
            r"|following\s+me|followed\s+me|child\s+(?:safety|abuse))\b",
            _I,
        ),
        ABUSE_REPLY,
    ),
    (
        "security",
        re.compile(
            r"\b(?:hacked|someone\s+(?:else\s+)?(?:logged\s+in|is\s+using|accessed|has\s+access|got\s+into)"
            r"|account\s+(?:was\s+)?(?:stolen|compromised|taken\s+over)|unauthori[sz]ed\s+"
            r"(?:login|access|activity))\b",
            _I,
        ),
        SECURITY_REPLY,
    ),
    (
        "billing",
        re.compile(
            r"\b(?:charged\s+(?:me\s+)?(?:twice|double|extra|wrongly)|double\s+charge[d]?"
            r"|(?:money|amount|payment)\s+(?:got\s+)?(?:deducted|debited)|paid\s+but"
            r"|refunds?|money\s+back|get\s+my\s+money|chargeback)\b",
            _I,
        ),
        BILLING_REPLY,
    ),
)


def classify_sensitive(text: str) -> tuple[str, str] | None:
    """(category, reply) when the message needs a fixed, human-oriented reply."""
    candidate = text or ""
    for category, pattern, reply in _RULES:
        if pattern.search(candidate):
            return category, reply
    return None
