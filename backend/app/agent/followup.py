"""Spot follow-up requests such as "explain more" or "in detail".

On their own these messages mean nothing to a search index, so the pipeline reuses the
previous question and answer to find the right material and to tell the model what to expand.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

_FOLLOWUP = re.compile(
    r"\b(?:"
    r"explain\s+(?:more|further|again|that|it|this|better|simply|clearly)"
    r"|(?:in|with)\s+(?:more\s+)?detail"
    r"|more\s+(?:details?|info|information|about\s+(?:that|this|it))"
    r"|tell\s+me\s+more|elaborate|expand|go\s+on|continue|keep\s+going"
    r"|what\s+do\s+you\s+mean|i\s+(?:do\s*n'?t|did\s*n'?t|don'?t)\s+(?:understand|get)"
    r"|simplif(?:y|ied)|step\s+by\s+step|(?:give|show)\s+(?:me\s+)?(?:an?\s+)?example"
    r"|clarify|break\s+it\s+down|and\s+then|why\s+is\s+that|how\s+so"
    r")\b",
    re.IGNORECASE,
)
_BARE = re.compile(r"^\W*(?:more|explain|details?|why)\W*$", re.IGNORECASE)
MAX_FOLLOWUP_WORDS = 8


def looks_like_followup(text: str) -> bool:
    """True for a short message asking for more on the previous answer."""
    candidate = (text or "").strip()
    if not candidate or len(candidate.split()) > MAX_FOLLOWUP_WORDS:
        return False
    return bool(_BARE.match(candidate) or _FOLLOWUP.search(candidate))


def is_followup(text: str, history: Sequence[dict[str, str]]) -> bool:
    """A follow-up only makes sense when the previous answer came from the knowledge base.

    Expanding a canned reply, a refusal or an answer that was not grounded would just spread it.
    """
    last = next((m for m in reversed(history) if m.get("role") == "assistant"), None)
    return bool(last and last.get("grounded")) and looks_like_followup(text)


def previous_exchange(history: Sequence[dict[str, str]]) -> tuple[str, str]:
    """The last user question and the assistant answer that followed it."""
    question = answer = ""
    for message in reversed(history):
        role, content = message.get("role"), message.get("content", "")
        if not answer and role == "assistant":
            answer = content
        elif answer and role == "user":
            question = content
            break
    return question, answer
