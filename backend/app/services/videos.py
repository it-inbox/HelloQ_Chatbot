"""Tutorial-video recommendations: whole-word keyword match first, then similarity."""

from __future__ import annotations

import json
import logging
import re
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

logger = logging.getLogger(__name__)

DEFAULT_CATALOG = Path(__file__).resolve().parent.parent / "content" / "videos.json"
_YOUTUBE_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com"}


def youtube_id(url: str) -> str | None:
    """The 11-character video id for an https YouTube link, or None."""
    try:
        parsed = urlparse(url)
    except ValueError:
        return None
    if parsed.scheme != "https":
        return None
    host = (parsed.hostname or "").lower()
    video_id = ""
    if host == "youtu.be":
        video_id = parsed.path.strip("/").split("/")[0]
    elif host in _YOUTUBE_HOSTS:
        if parsed.path == "/watch":
            video_id = (parse_qs(parsed.query).get("v") or [""])[0]
        else:
            parts = [p for p in parsed.path.split("/") if p]
            if len(parts) >= 2 and parts[0] in ("embed", "shorts", "live"):
                video_id = parts[1]
    return video_id if _YOUTUBE_ID.match(video_id) else None


@dataclass(frozen=True)
class Video:
    id: str
    title: str
    url: str
    description: str
    keywords: tuple[str, ...]
    video_id: str


def load_catalog(path: Path = DEFAULT_CATALOG) -> list[Video]:
    videos: list[Video] = []
    for entry in json.loads(path.read_text(encoding="utf-8")):
        if not entry.get("url", "").strip():
            logger.info("Video %s has no link yet; skipped until a YouTube link is added", entry.get("id"))
            continue
        vid = youtube_id(entry["url"])
        if vid is None:
            logger.warning("Skipping video %s: not a valid YouTube https link", entry.get("id"))
            continue
        videos.append(
            Video(
                id=entry["id"],
                title=entry["title"],
                url=entry["url"],
                description=entry.get("description", ""),
                keywords=tuple(k.lower() for k in entry.get("keywords", [])),
                video_id=vid,
            )
        )
    return videos


def _keyword_pattern(keyword: str) -> re.Pattern[str]:
    return re.compile(r"(?<!\w)" + re.escape(keyword) + r"(?!\w)")


def _dot(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=False))


class VideoRecommender:
    """Pick a tutorial video only when it is clearly about what the visitor asked.

    Three checks, all of which must pass when embeddings are available:
    1. the question is similar enough to the video (``threshold``; a keyword hit lowers the bar
       to ``keyword_threshold`` because it already shows the topic),
    2. the answer the visitor is about to read is also about that video (``answer_threshold``),
    3. the video is the best of the catalogue.
    Otherwise no video is shown: no video is better than an unrelated one.
    """

    def __init__(
        self,
        videos: Sequence[Video],
        embed: Callable[[list[str]], list[list[float]]] | None = None,
        threshold: float = 0.55,
        keyword_threshold: float = 0.35,
        answer_threshold: float = 0.30,
    ):
        self._videos = list(videos)
        self._embed = embed
        self._threshold = threshold
        self._keyword_threshold = keyword_threshold
        self._answer_threshold = answer_threshold
        self._patterns = {v.id: [_keyword_pattern(k) for k in v.keywords] for v in self._videos}
        self._vectors: list[list[float]] | None = None
        self._lock = threading.Lock()

    @staticmethod
    def _payload(video: Video, score: float) -> dict[str, Any]:
        return {
            "id": video.id,
            "title": video.title,
            "url": video.url,
            "description": video.description,
            "video_id": video.video_id,
            "score": round(score, 3),
        }

    def _by_keyword(self, text: str) -> Video | None:
        best: tuple[int, int, Video] | None = None
        for video in self._videos:
            hits = [
                k for k, p in zip(video.keywords, self._patterns[video.id], strict=True) if p.search(text)
            ]
            if not hits:
                continue
            rank = (max(len(k) for k in hits), len(hits))
            if best is None or rank > best[:2]:
                best = (rank[0], rank[1], video)
        return best[2] if best else None

    def _video_vectors(self) -> list[list[float]]:
        with self._lock:  # computed once, then reused for every request
            if self._vectors is None:
                assert self._embed is not None
                texts = [
                    f"{v.title}. {v.description} Keywords: {', '.join(v.keywords)}" for v in self._videos
                ]
                self._vectors = self._embed(texts)
            return self._vectors

    def recommend(self, question: str, answer: str = "") -> dict[str, Any] | None:
        text = " ".join((question or "").lower().split())
        if not text or not self._videos:
            return None

        keyword_video = self._by_keyword(text)
        if self._embed is None:
            return self._payload(keyword_video, 1.0) if keyword_video else None  # keyword-only mode

        vectors = self._video_vectors()
        answer_text = " ".join((answer or "").split())[:600]
        # One call for both texts: with a hosted embedding API that is one round trip, not two.
        embedded = self._embed([text, answer_text] if answer_text else [text])
        query = embedded[0]
        scores = [_dot(query, vector) for vector in vectors]
        best = max(range(len(scores)), key=scores.__getitem__)
        chosen: int | None = None
        if scores[best] >= self._threshold:
            chosen = best
        elif keyword_video is not None:
            index = self._videos.index(keyword_video)
            if scores[index] >= self._keyword_threshold:
                chosen = index

        if chosen is not None and answer_text:
            answer_score = _dot(embedded[1], vectors[chosen])
            if answer_score < self._answer_threshold:
                logger.info(
                    "Video %s dropped: the answer is not about it (%.2f)",
                    self._videos[chosen].id,
                    answer_score,
                )
                chosen = None

        logger.info(
            "video best=%s score=%.2f keyword=%s shown=%s",
            self._videos[best].id,
            scores[best],
            keyword_video.id if keyword_video else "-",
            self._videos[chosen].id if chosen is not None else "no",
        )
        return self._payload(self._videos[chosen], scores[chosen]) if chosen is not None else None
