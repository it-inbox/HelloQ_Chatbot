"""Read the vision model's structured description of an uploaded screenshot.

The vision prompt asks for an ``APP:`` line (HelloQ, OTHER or UNKNOWN). A word list is a second
opinion, so a screenshot of an installer or a terminal is never treated as a HelloQ screen.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_APP_LINE = re.compile(r"^\s*APP\s*:\s*([A-Za-z]+)[^\n]*\n?", re.IGNORECASE | re.MULTILINE)
_OTHER_SOFTWARE = re.compile(
    r"\b(?:docker|wsl|windows\s+(?:installer|setup|update|defender)|terminal|command\s+prompt|powershell"
    r"|visual\s+studio|vs\s*code|excel|word|chrome\s+settings|play\s+store|bios|linux|ubuntu|github"
    r"|installing\s+\w+)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ImageInfo:
    app: str  # "helloq" | "other" | "unknown"
    description: str


def parse_vision(raw: str) -> ImageInfo:
    text = raw or ""
    match = _APP_LINE.search(text)
    label = match.group(1).lower() if match else ""
    description = _APP_LINE.sub("", text, count=1).strip() if match else text.strip()
    app = {"helloq": "helloq", "other": "other"}.get(label, "unknown")
    mentions_helloq = "helloq" in description.lower()
    if app != "other" and _OTHER_SOFTWARE.search(description) and not mentions_helloq:
        app = "other"
    if app == "unknown" and mentions_helloq:
        app = "helloq"
    return ImageInfo(app, description)
