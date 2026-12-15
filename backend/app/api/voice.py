from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile

from app.api.deps import (
    Principal,
    client_ip,
    enforce,
    get_container,
    require_principal,
    require_ready,
)
from app.api.schemas import SpeakRequest, TranscribeResponse
from app.services.audio import concat_wavs, split_for_tts, strip_markdown

logger = logging.getLogger(__name__)
router = APIRouter(tags=["voice"])

MAX_AUDIO_BYTES = 10_000_000
ALLOWED_AUDIO_TYPES = {
    "audio/webm",
    "video/webm",
    "audio/ogg",
    "audio/mp4",
    "audio/mpeg",
    "audio/wav",
    "audio/x-wav",
}


@router.post("/transcribe", response_model=TranscribeResponse)
def transcribe(
    request: Request,
    file: UploadFile = File(...),
    principal: Principal = Depends(require_principal),
) -> TranscribeResponse:
    container = get_container(request)
    require_ready(container)
    enforce(container, container.limits.voice_session_minute, principal.session_id)
    enforce(container, container.limits.chat_ip_minute, client_ip(request))

    content_type = (file.content_type or "").split(";")[0].strip().lower()
    if content_type not in ALLOWED_AUDIO_TYPES:
        raise HTTPException(415, "Unsupported audio format.")
    data = file.file.read(MAX_AUDIO_BYTES + 1)
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "The recording is too long (10 MB maximum).")
    if not data:
        raise HTTPException(400, "The recording was empty.")

    try:
        return TranscribeResponse(text=container.groq.transcribe(data, content_type))
    except Exception:
        logger.exception("Transcription failed")
        raise HTTPException(502, "Speech recognition is unavailable right now.") from None


@router.post("/speak")
def speak(
    payload: SpeakRequest,
    request: Request,
    principal: Principal = Depends(require_principal),
) -> Response:
    container = get_container(request)
    require_ready(container)
    enforce(container, container.limits.voice_session_minute, principal.session_id)
    enforce(container, container.limits.chat_ip_minute, client_ip(request))

    chunks = split_for_tts(strip_markdown(payload.text))
    if not chunks:
        raise HTTPException(400, "There is nothing to read aloud.")

    try:
        audio = concat_wavs([container.groq.speak(chunk) for chunk in chunks])
    except Exception:
        logger.exception("Speech synthesis failed")
        raise HTTPException(502, "Reading aloud is unavailable right now.") from None
    return Response(content=audio, media_type="audio/wav")
