"""Groq client for chat, image description, speech-to-text and text-to-speech."""

from __future__ import annotations

import contextlib
import io
import logging
import os
import tempfile
from pathlib import Path
from typing import Any

from app.infra.tracing import traceable

logger = logging.getLogger(__name__)

VISION_PROMPT = (
    "You help a support assistant for the HelloQ dating app. Reply in exactly this format.\n"
    "APP: HelloQ, OTHER or UNKNOWN. HelloQ only if the screenshot clearly shows the HelloQ app "
    "or website (its name, logo or its screens). OTHER if it is any other software, website, "
    "installer, terminal or document. UNKNOWN if you cannot tell.\n"
    "SCREEN: the name of the screen in a few words.\n"
    "DETAILS: what is visibly present: buttons, forms, navigation and any error message, with "
    "important text transcribed exactly. Do not transcribe names, phone numbers, emails, OTPs, "
    "passwords or card numbers; write [personal data] instead. Do not guess at hidden behaviour. "
    "If the screenshot is unclear, say so."
)

_AUDIO_EXTENSIONS = {
    "audio/webm": "webm",
    "video/webm": "webm",
    "audio/ogg": "ogg",
    "audio/mp4": "m4a",
    "audio/mpeg": "mp3",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
}


class OpenAIChat:
    """Chat answers from the OpenAI API (plain HTTPS with httpx, no extra SDK)."""

    def __init__(
        self,
        api_key: str,
        model: str,
        base_url: str = "https://api.openai.com/v1",
        max_answer_tokens: int = 1024,
        timeout: float = 20.0,
    ):
        import httpx

        self._http = httpx.Client(timeout=timeout)
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._key = api_key
        self._model = model
        self._max_answer_tokens = max_answer_tokens

    @traceable(name="openai_chat", run_type="llm")
    def complete(self, system: str, messages: list[dict[str, str]]) -> str:
        payload = {
            "model": self._model,
            "messages": [{"role": "system", "content": system}, *messages],
            "max_completion_tokens": self._max_answer_tokens,
        }
        response = self._http.post(self._url, json=payload, headers={"Authorization": f"Bearer {self._key}"})
        response.raise_for_status()  # the message never contains the key
        choice = response.json()["choices"][0]
        text = (choice["message"].get("content") or "").strip()
        if text and choice.get("finish_reason") == "length":
            text += "\n\n…(shortened. Ask me to continue for the rest.)"
        return text


class FallbackChat:
    """Try the main chat model; if it fails or returns nothing, answer with the backup model."""

    def __init__(self, primary: Any, backup: Any, primary_name: str = "primary", backup_name: str = "backup"):
        self._primary = primary
        self._backup = backup
        self._names = (primary_name, backup_name)

    def complete(self, system: str, messages: list[dict[str, str]]) -> str:
        try:
            text = self._primary.complete(system, messages)
            if text and text.strip():
                return text
            logger.warning("%s returned an empty answer; using %s", *self._names)
        except Exception as exc:
            # Log the error type only: provider errors can echo request details.
            logger.warning(
                "%s chat failed (%s); using %s", self._names[0], type(exc).__name__, self._names[1]
            )
        return self._backup.complete(system, messages)


class GroqService:
    def __init__(
        self,
        api_key: str,
        chat_model: str,
        vision_model: str,
        stt_model: str,
        tts_model: str,
        tts_voice: str = "austin",
        reasoning_effort: str = "low",
        max_answer_tokens: int = 1024,
        timeout: float = 45.0,
    ):
        from groq import Groq

        self._client: Any = Groq(api_key=api_key, timeout=timeout, max_retries=1)
        self._chat_model = chat_model
        self._vision_model = vision_model
        self._stt_model = stt_model
        self._tts_model = tts_model
        self._tts_voice = tts_voice
        self._reasoning_effort = reasoning_effort
        self._max_answer_tokens = max_answer_tokens

    @traceable(name="groq_chat", run_type="llm")
    def complete(self, system: str, messages: list[dict[str, str]]) -> str:
        kwargs: dict[str, Any] = {
            "model": self._chat_model,
            "messages": [{"role": "system", "content": system}, *messages],
            "temperature": 0.1,
            "max_completion_tokens": self._max_answer_tokens,
        }
        # gpt-oss models "think" before answering; keep that short so the reasoning does not
        # use up the token budget and leave an empty reply.
        if self._reasoning_effort and self._chat_model.startswith("openai/gpt-oss"):
            kwargs["extra_body"] = {"reasoning_effort": self._reasoning_effort}
        response = self._client.chat.completions.create(**kwargs)
        choice = response.choices[0]
        text = choice.message.content or ""
        if text and getattr(choice, "finish_reason", "") == "length":
            text = text.rstrip() + "\n\n…(shortened. Ask me to continue for the rest.)"
        return text

    @traceable(name="groq_vision", run_type="llm")
    def describe_image(self, data_url: str) -> str:
        response = self._client.chat.completions.create(
            model=self._vision_model,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": VISION_PROMPT},
                        {"type": "image_url", "image_url": {"url": data_url}},
                    ],
                }
            ],
            max_completion_tokens=400,
        )
        return response.choices[0].message.content or ""

    def transcribe(self, audio: bytes, content_type: str = "audio/webm") -> str:
        extension = _AUDIO_EXTENSIONS.get(content_type.split(";")[0].strip().lower(), "webm")
        buffer = io.BytesIO(audio)
        buffer.name = f"voice.{extension}"
        result = self._client.audio.transcriptions.create(model=self._stt_model, file=buffer)
        return (result.text or "").strip()

    def speak(self, text: str) -> bytes:
        response = self._client.audio.speech.create(
            model=self._tts_model,
            voice=self._tts_voice,
            input=text,
            response_format="wav",
        )
        # Write via a closed temp file so this also works on Windows.
        fd, path = tempfile.mkstemp(suffix=".wav")
        os.close(fd)
        try:
            response.write_to_file(path)
            return Path(path).read_bytes()
        finally:
            with contextlib.suppress(OSError):
                os.remove(path)
