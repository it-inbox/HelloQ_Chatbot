from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.guardrails.input import MAX_MESSAGE_CHARS
from app.services.images import MAX_DATA_URL_CHARS


class SessionResponse(BaseModel):
    token: str
    expires_in: int


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)
    image_data: str | None = Field(default=None, max_length=MAX_DATA_URL_CHARS)


class SourceOut(BaseModel):
    type: Literal["website", "document", "web"]
    title: str = ""
    url: str | None = None
    page: int | None = None


class VideoOut(BaseModel):
    id: str
    title: str
    url: str
    description: str = ""
    video_id: str
    score: float | None = None


class ChatResponse(BaseModel):
    answer: str
    sources: list[SourceOut] = []
    recommended_video: VideoOut | None = None
    cached: bool = False


class TranscribeResponse(BaseModel):
    text: str


class SpeakRequest(BaseModel):
    text: str = Field(min_length=1, max_length=3000)


class AdminLoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=200)


class AdminTokenResponse(BaseModel):
    token: str
    expires_in: int


class DocumentOut(BaseModel):
    id: str
    filename: str
    title: str
    status: Literal["queued", "processing", "done", "failed"]
    size_bytes: int = 0
    chunks: int = 0
    pages: int = 0
    error: str = ""
    uploaded_at: datetime
    updated_at: datetime
