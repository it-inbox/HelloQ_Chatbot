"""Split text into overlapping chunks that respect paragraph and sentence breaks.

The demo cut text every N characters, often mid-word. These chunks start and end
on natural boundaries, which retrieves noticeably better.
"""

from __future__ import annotations

import re

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(\[])")


def clean_text(raw: str) -> str:
    """Normalise whitespace but keep paragraph breaks."""
    text = raw.replace("\r\n", "\n").replace("\r", "\n").replace(" ", " ")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    text = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _hard_split(text: str, max_chars: int) -> list[str]:
    """Split text with no usable sentence breaks on word boundaries."""
    pieces: list[str] = []
    current = ""
    for word in text.split():
        while len(word) > max_chars:  # a single huge token such as a long URL
            if current:
                pieces.append(current)
                current = ""
            pieces.append(word[:max_chars])
            word = word[max_chars:]
        candidate = f"{current} {word}".strip()
        if len(candidate) <= max_chars:
            current = candidate
        else:
            pieces.append(current)
            current = word
    if current:
        pieces.append(current)
    return pieces


def _units(text: str, max_chars: int) -> list[str]:
    """Break text into pieces that are each at most ``max_chars`` long."""
    units: list[str] = []
    for paragraph in re.split(r"\n{2,}", text):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        if len(paragraph) <= max_chars:
            units.append(paragraph)
            continue
        for sentence in _SENTENCE_SPLIT.split(paragraph):
            sentence = sentence.strip()
            if not sentence:
                continue
            if len(sentence) <= max_chars:
                units.append(sentence)
            else:
                units.extend(_hard_split(sentence, max_chars))
    return units


def _overlap_tail(previous: str, overlap: int) -> str:
    """The last ``overlap`` characters of ``previous``, starting at a word boundary."""
    if overlap <= 0:
        return ""
    if len(previous) <= overlap:
        return previous
    tail = previous[-overlap:]
    boundary = re.search(r"\s", tail)
    return tail[boundary.end() :] if boundary else ""


def chunk_text(
    text: str,
    max_chars: int = 1000,
    overlap: int = 150,
    min_chars: int = 80,
) -> list[str]:
    """Return chunks of at most ``max_chars`` characters.

    Consecutive chunks share roughly ``overlap`` characters so an answer that
    straddles a boundary can still be found. Chunks shorter than ``min_chars``
    (navigation crumbs, page numbers) are dropped.
    """
    if max_chars <= 0 or overlap >= max_chars:
        raise ValueError("overlap must be smaller than max_chars")

    units = _units(clean_text(text), max_chars)
    chunks: list[str] = []
    current = ""
    for unit in units:
        candidate = f"{current}\n{unit}" if current else unit
        if len(candidate) <= max_chars:
            current = candidate
            continue
        if current:
            chunks.append(current)
            tail = _overlap_tail(current, overlap)
            seeded = f"{tail}\n{unit}" if tail else unit
            current = seeded if len(seeded) <= max_chars else unit
        else:
            current = unit
    if current:
        chunks.append(current)

    return [c for c in chunks if len(c) >= min_chars]
