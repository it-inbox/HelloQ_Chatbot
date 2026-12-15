"""Chat log and document storage (MongoDB in production, memory for tests)."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from app.storage.memory import MemoryRepo
from app.storage.repository import ChatRepository

if TYPE_CHECKING:
    from app.config import Settings

logger = logging.getLogger(__name__)


def build_repo(settings: Settings) -> ChatRepository:
    """MongoDB if MONGO_URI is set, otherwise memory (development only: data is lost)."""
    if not settings.mongo_uri:
        logger.warning("MONGO_URI is not set: chat logs and documents are kept in memory only")
        return MemoryRepo()
    from app.storage.mongo import MongoRepo

    repo = MongoRepo(settings.mongo_uri, settings.mongo_db, settings.chat_log_retention_days)
    try:
        repo.ensure_indexes()
    except Exception:
        if settings.is_production:
            raise
        logger.exception("Could not reach MongoDB; falling back to memory for this run")
        return MemoryRepo()
    logger.info(
        "MongoDB connected (db=%s, retention=%s days)", settings.mongo_db, settings.chat_log_retention_days
    )
    return repo


__all__ = ["ChatRepository", "MemoryRepo", "build_repo"]
