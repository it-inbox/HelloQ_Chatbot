"""Validation of screenshots uploaded as data URLs."""

from __future__ import annotations

import base64
import binascii

MAX_IMAGE_BYTES = 5_000_000
# Base64 grows data by 4/3; leave room for the "data:image/png;base64," prefix.
MAX_DATA_URL_CHARS = MAX_IMAGE_BYTES * 4 // 3 + 200
ALLOWED_MIME = ("image/jpeg", "image/png", "image/webp")


class ImageError(ValueError):
    """The upload is not an acceptable image. The message is safe to show to users."""


def _detect_mime(raw: bytes) -> str | None:
    if raw.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    return None


def validate_data_url(data_url: str) -> tuple[str, int]:
    """Check a ``data:image/...;base64,...`` string. Returns (mime type, size in bytes)."""
    if len(data_url) > MAX_DATA_URL_CHARS:
        raise ImageError("The image is too large. Please use one under 5 MB.")
    header, separator, payload = data_url.partition(",")
    if not separator or not header.startswith("data:") or not header.endswith(";base64"):
        raise ImageError("The image could not be read. Please upload a PNG, JPEG or WebP file.")
    declared = header[5:].split(";")[0].lower()
    if declared not in ALLOWED_MIME:
        raise ImageError("Only PNG, JPEG and WebP images are supported.")
    try:
        raw = base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError):
        raise ImageError("The image could not be read. Please try another file.") from None
    if len(raw) > MAX_IMAGE_BYTES:
        raise ImageError("The image is too large. Please use one under 5 MB.")
    actual = _detect_mime(raw)
    if actual is None or actual != declared:
        raise ImageError("The file does not look like a valid PNG, JPEG or WebP image.")
    return actual, len(raw)
