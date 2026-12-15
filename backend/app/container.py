"""Builds every long-lived object once at startup and hands them to the routes."""

from __future__ import annotations

import logging
import secrets
from dataclasses import dataclass
from typing import Any

from app.admin.auth import AdminAuth
from app.agent.deps import AgentDeps, AgentSettings
from app.config import Settings
from app.infra.abuse import AbuseGuard
from app.infra.answer_cache import AnswerCache
from app.infra.history import HistoryStore
from app.infra.kv import KeyValueStore, build_kv
from app.infra.rate_limit import DailyBudget, Limit, RateLimiter
from app.infra.security import SessionTokens
from app.storage import build_repo
from app.storage.recorder import TurnRecorder

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Limits:
    session_create_ip_minute: Limit
    chat_session_minute: Limit
    chat_ip_minute: Limit
    chat_ip_day: Limit
    voice_session_minute: Limit
    admin_login_ip_minute: Limit

    @classmethod
    def from_settings(cls, s: Settings) -> Limits:
        return cls(
            session_create_ip_minute=Limit("session-ip-min", s.rate_session_creates_per_ip_minute, 60),
            chat_session_minute=Limit("chat-session-min", s.rate_chat_per_session_minute, 60),
            chat_ip_minute=Limit("chat-ip-min", s.rate_chat_per_ip_minute, 60),
            chat_ip_day=Limit("chat-ip-day", s.rate_chat_per_ip_day, 86400),
            voice_session_minute=Limit("voice-session-min", s.rate_voice_per_session_minute, 60),
            admin_login_ip_minute=Limit("admin-login-ip-min", s.rate_admin_login_per_ip_minute, 60),
        )


@dataclass
class Container:
    settings: Settings
    kv: KeyValueStore
    tokens: SessionTokens
    limiter: RateLimiter
    limits: Limits
    budget: DailyBudget
    history: HistoryStore
    cache: AnswerCache
    repo: Any = None  # chat log + documents (MongoRepo or MemoryRepo)
    recorder: Any = None  # TurnRecorder
    admin: Any = None  # AdminAuth, or None when ADMIN_PASSWORD_HASH is not set
    embedder: Any = None  # used by dashboard PDF uploads
    vector_store: Any = None
    abuse: Any = None  # AbuseGuard: temporary lock-out after repeated attacks
    groq: Any = None  # GroqService when configured
    graph: Any = None  # compiled LangGraph when configured
    ready: bool = False
    not_ready_reason: str = ""


def _session_secret(settings: Settings) -> str:
    if settings.session_secret:
        return settings.session_secret
    logger.warning(
        "SESSION_SECRET is not set: using a temporary secret. Visitor sessions will reset "
        "whenever the server restarts. Set SESSION_SECRET before deploying."
    )
    return secrets.token_urlsafe(32)


def build_container(settings: Settings) -> Container:
    problems = settings.production_problems() if settings.is_production else []
    if problems:
        raise RuntimeError("Refusing to start in production: " + "; ".join(problems))

    if settings.use_system_truststore:
        try:
            import truststore

            truststore.inject_into_ssl()
        except ImportError:
            logger.info("truststore is not installed; using the default certificate bundle")

    kv = build_kv(settings.redis_url or None, settings.redis_prefix)
    secret = _session_secret(settings)
    repo = build_repo(settings)
    container = Container(
        settings=settings,
        kv=kv,
        tokens=SessionTokens(secret, settings.session_ttl_seconds),
        limiter=RateLimiter(kv),
        limits=Limits.from_settings(settings),
        budget=DailyBudget(kv, "llm", settings.daily_llm_message_cap),
        history=HistoryStore(
            kv,
            ttl_seconds=settings.history_ttl_seconds,
            max_messages=settings.history_max_messages,
        ),
        cache=AnswerCache(kv, settings.answer_cache_ttl_seconds),
        abuse=AbuseGuard(kv),
        repo=repo,
        recorder=TurnRecorder(repo, kv, settings.history_ttl_seconds),
        admin=(
            AdminAuth(
                settings.admin_username,
                settings.admin_password_hash,
                secret,
                settings.admin_token_ttl_seconds,
            )
            if settings.admin_enabled
            else None
        ),
    )
    if not settings.admin_enabled:
        logger.warning("ADMIN_PASSWORD_HASH is not set: the dashboard login is disabled")
    try:
        repo.fail_unfinished_documents("Interrupted by a server restart. Please upload it again.")
    except Exception:
        logger.exception("Could not clean up unfinished documents")

    if not settings.providers_configured:
        container.not_ready_reason = (
            "GROQ_API_KEY, MONGO_URI and (for EMBED_PROVIDER=openai) OPENAI_API_KEY are not all set"
        )
        logger.warning("%s: the chat endpoints will return 503", container.not_ready_reason)
        return container

    try:
        _connect_providers(container)
    except Exception as exc:
        container.not_ready_reason = f"startup failed: {exc.__class__.__name__}"
        logger.exception("Could not start the assistant")
        if settings.is_production:
            raise
    return container


def _connect_providers(container: Container) -> None:
    # Imported here so unit tests and tooling do not need the heavy provider SDKs.
    from app.agent.graph import build_graph
    from app.guardrails.nemo import build_nemo_rails
    from app.services.embeddings import build_embedder
    from app.services.llm import FallbackChat, GroqService, OpenAIChat
    from app.services.retriever import KnowledgeRetriever
    from app.services.vector_store import vector_store_from_settings
    from app.services.videos import VideoRecommender, load_catalog
    from app.services.web_search import NullWebSearch, TavilyWebSearch

    s = container.settings

    embedder = build_embedder(s)
    embedder.warm_up()

    store = vector_store_from_settings(s)
    store.connect()

    groq = GroqService(
        api_key=s.groq_api_key,
        chat_model=s.groq_chat_model,
        vision_model=s.groq_vision_model,
        stt_model=s.groq_stt_model,
        tts_model=s.groq_tts_model,
        tts_voice=s.groq_tts_voice,
        reasoning_effort=s.groq_reasoning_effort,
        max_answer_tokens=s.groq_max_answer_tokens,
        timeout=s.groq_timeout_seconds,
    )

    chat: Any = groq
    if s.chat_provider.lower() == "openai" and s.openai_api_key:
        chat = FallbackChat(
            OpenAIChat(
                api_key=s.openai_api_key,
                model=s.openai_chat_model,
                base_url=s.openai_base_url,
                max_answer_tokens=s.openai_max_answer_tokens,
                timeout=s.openai_chat_timeout_seconds,
            ),
            groq,
            primary_name="OpenAI",
            backup_name="Groq",
        )

    web = (
        TavilyWebSearch(s.tavily_api_key, include_domains=s.web_domains) if s.web_enabled else NullWebSearch()
    )

    deps = AgentDeps(
        retriever=KnowledgeRetriever(embedder, store, min_score=s.min_context_score),
        web=web,
        llm=chat,
        budget=container.budget,
        videos=VideoRecommender(
            load_catalog(),
            embed=embedder.embed,
            threshold=s.video_min_score,
            keyword_threshold=s.video_keyword_min_score,
            answer_threshold=s.video_answer_min_score,
        ),
        rails=build_nemo_rails(s),
        settings=AgentSettings(
            min_evidence_score=s.min_evidence_score,
            min_context_score=s.min_context_score,
            min_support_ratio=s.min_support_ratio,
            top_k=s.retrieval_top_k,
            allowed_link_hosts=s.link_hosts,
        ),
    )
    container.groq = groq
    container.embedder = embedder
    container.vector_store = store
    container.graph = build_graph(deps)
    container.ready = True
    logger.info(
        "Assistant ready (vector index=%s, embeddings=%s/%s, NeMo rails=%s, web fallback=%s)",
        s.atlas_vector_index,
        s.embed_provider,
        s.embed_model,
        s.nemo_mode,
        "on" if s.web_enabled else "off",
    )
