"""Text-to-speech helpers.

Groq's TTS accepts only about 200 characters per request, so long answers are
split into sentences, synthesised one by one, and joined back into one WAV.
"""

from __future__ import annotations

import io
import re
import wave

TTS_CHUNK_CHARS = 200
TTS_MAX_CHUNKS = 5


def strip_markdown(text: str) -> str:
    """Remove formatting so it is not read aloud ("asterisk asterisk...")."""
    text = re.sub(r"```.*?```", " ", text, flags=re.DOTALL)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"^\s{0,3}#{1,6}\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+", "", text, flags=re.MULTILINE)
    text = re.sub(r"[*_`>~|]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _wrap(sentence: str, limit: int) -> list[str]:
    pieces: list[str] = []
    current = ""
    for word in sentence.split():
        word = word[:limit]
        candidate = f"{current} {word}".strip()
        if len(candidate) <= limit:
            current = candidate
        else:
            pieces.append(current)
            current = word
    if current:
        pieces.append(current)
    return pieces


def split_for_tts(
    text: str,
    limit: int = TTS_CHUNK_CHARS,
    max_chunks: int = TTS_MAX_CHUNKS,
) -> list[str]:
    """Pack whole sentences into chunks of at most ``limit`` characters."""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        for piece in [sentence] if len(sentence) <= limit else _wrap(sentence, limit):
            candidate = f"{current} {piece}".strip()
            if len(candidate) <= limit:
                current = candidate
            else:
                chunks.append(current)
                current = piece
    if current:
        chunks.append(current)
    return chunks[:max_chunks]


def concat_wavs(parts: list[bytes]) -> bytes:
    """Join WAV files that share the same format into a single WAV."""
    if not parts:
        raise ValueError("no audio to join")
    if len(parts) == 1:
        return parts[0]

    frames: list[bytes] = []
    fmt: tuple[int, int, int] | None = None
    for part in parts:
        with wave.open(io.BytesIO(part), "rb") as reader:
            current = (reader.getnchannels(), reader.getsampwidth(), reader.getframerate())
            if fmt is None:
                fmt = current
            elif current != fmt:
                raise ValueError("WAV chunks have different formats")
            frames.append(reader.readframes(reader.getnframes()))

    assert fmt is not None
    out = io.BytesIO()
    with wave.open(out, "wb") as writer:
        writer.setnchannels(fmt[0])
        writer.setsampwidth(fmt[1])
        writer.setframerate(fmt[2])
        for chunk in frames:
            writer.writeframes(chunk)
    return out.getvalue()
