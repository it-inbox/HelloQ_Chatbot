"""All configuration comes from environment variables (or a local .env file)."""

from __future__ import annotations

import logging
from functools import lru_cache
from typing import Literal

from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Exports .env values into os.environ so libraries that read the environment
# directly (LangSmith's LANGSMITH_* variables) see them too.
load_dotenv()

logger = logging.getLogger(__name__)


def _split(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    # --- runtime -------------------------------------------------------------------
    app_env: Literal["development", "production"] = "development"
    log_level: str = "INFO"
    log_questions: bool = False  # keep visitor text out of logs unless debugging
    use_system_truststore: bool = True  # trust the OS certificate store (corporate proxies)

    # --- web / security ------------------------------------------------------------
    allowed_origins: str = "http://localhost:8000,http://127.0.0.1:8000"
    embed_allowed_origins: str = ""  # sites allowed to embed the chat in an <iframe>
    session_secret: str = ""
    session_ttl_seconds: int = 43200
    api_token: str = ""  # optional bearer token for scripts and server-to-server calls
    allowed_link_hosts: str = "thehelloq.com,www.thehelloq.com"

    # --- Redis ---------------------------------------------------------------------
    redis_url: str = "redis://localhost:6379/0"
    redis_prefix: str = "helloq:"

    # --- MongoDB (chat log, uploaded documents) -----------------------------------
    mongo_uri: str = ""  # MongoDB Atlas connection string. Needed for the knowledge base (vector search)
    mongo_db: str = "helloq"
    chat_log_retention_days: int = 90  # chats older than this are deleted by MongoDB itself; 0 = keep

    # --- admin dashboard -----------------------------------------------------------
    admin_username: str = "admin"
    admin_password_hash: str = ""  # empty disables the dashboard login. See scripts/hash_password.py
    admin_token_ttl_seconds: int = 28800
    max_upload_mb: int = 20

    # --- Groq ----------------------------------------------------------------------
    groq_api_key: str = ""
    groq_chat_model: str = "openai/gpt-oss-20b"
    groq_vision_model: str = "qwen/qwen3.8-27b"
    groq_stt_model: str = "whisper-large-v3-turbo"
    groq_tts_model: str = "canopylabs/orpheus-v1-english"
    groq_tts_voice: str = "austin"
    groq_reasoning_effort: str = "low"
    groq_max_answer_tokens: int = 1024
    groq_timeout_seconds: float = 45.0

    # --- Atlas Vector Search (the knowledge base lives in MongoDB Atlas) ------------
    atlas_vector_collection: str = (
        "kb_chunks_v2"  # v2 = 1536-dimension OpenAI vectors (v1 held 384-dimension MiniLM)
    )
    atlas_vector_index: str = "kb_vector_index_v2"
    atlas_create_index: bool = True  # create the vector index at start-up if it does not exist
    atlas_num_candidates: int = Field(default=150, ge=10, le=10000)

    # --- embeddings ----------------------------------------------------------------
    # "openai" calls the OpenAI embeddings API; "local" runs a sentence-transformers model in the container.
    # Changing the model changes the vector size: use a NEW collection and index, then re-embed
    # (python -m scripts.reembed_kb). See docs/embeddings.md.
    embed_provider: str = "openai"
    embed_model: str = "text-embedding-3-small"
    embed_dim: int = 1536
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    # Chat answers: OpenAI first, Groq as the backup (used when OpenAI errors, times out or returns
    # nothing). Without OPENAI_API_KEY, or with CHAT_PROVIDER=groq, only Groq is used.
    chat_provider: str = "openai"
    openai_chat_model: str = "gpt-6-luna"
    openai_max_answer_tokens: int = 1024
    openai_chat_timeout_seconds: float = 20.0
    embed_timeout_seconds: float = 15.0

    # --- NeMo Guardrails (extra LLM-based checks after our own rules) ----------------
    # off: not used.  log: checks run in the background and are only logged (nothing is blocked,
    # no delay for the visitor).  enforce: the reply waits for the check and a "block" is honoured.
    nemo_mode: str = "log"
    nemo_input_rail: bool = True  # "self check input" on the visitor's message
    nemo_output_rail: bool = True  # "self check output" on the answer before it is shown
    nemo_model: str = ""  # Groq model for the checks; empty = GROQ_CHAT_MODEL (a small fast model is cheaper)
    nemo_base_url: str = "https://api.groq.com/openai/v1"
    nemo_timeout_seconds: float = 6.0  # enforce mode: if the check takes longer, the reply goes out unchecked

    # --- retrieval behaviour -------------------------------------------------------
    retrieval_top_k: int = Field(default=5, ge=1, le=20)
    min_evidence_score: float = 0.42
    min_context_score: float = 0.30
    video_min_score: float = 0.55  # question-to-video similarity needed to show a video
    video_keyword_min_score: float = 0.35  # lower bar when a catalogue keyword also matches
    video_answer_min_score: float = 0.30  # the answer must be about the video too
    min_support_ratio: float = 0.55  # answers built mostly from outside the knowledge base are dropped
    history_ttl_seconds: int = 1800
    history_max_messages: int = 12
    answer_cache_ttl_seconds: int = 3600  # 0 disables the cache

    # --- optional web-search fallback ----------------------------------------------
    tavily_api_key: str = ""
    web_fallback_enabled: bool = False
    web_include_domains: str = ""

    # --- limits (0 on a daily cap means unlimited) ---------------------------------
    rate_session_creates_per_ip_minute: int = 10
    rate_chat_per_session_minute: int = 15
    rate_chat_per_ip_minute: int = 30
    rate_chat_per_ip_day: int = 300
    rate_voice_per_session_minute: int = 8
    rate_admin_login_per_ip_minute: int = 5
    daily_llm_message_cap: int = 3000

    # --- derived -------------------------------------------------------------------
    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def origins(self) -> list[str]:
        return _split(self.allowed_origins)

    @property
    def embed_origins(self) -> list[str]:
        return _split(self.embed_allowed_origins)

    @property
    def link_hosts(self) -> tuple[str, ...]:
        return tuple(_split(self.allowed_link_hosts))

    @property
    def web_domains(self) -> list[str]:
        return _split(self.web_include_domains)

    @property
    def web_enabled(self) -> bool:
        return bool(self.web_fallback_enabled and self.tavily_api_key)

    @property
    def admin_enabled(self) -> bool:
        return bool(self.admin_password_hash)

    @property
    def providers_configured(self) -> bool:
        embeddings_ready = self.embed_provider.lower() == "local" or bool(self.openai_api_key)
        return bool(self.groq_api_key and self.mongo_uri and embeddings_ready)

    def production_problems(self) -> list[str]:
        """Things that must be fixed before this can run safely in production."""
        problems: list[str] = []
        if len(self.session_secret) < 32:
            problems.append("SESSION_SECRET must be set to at least 32 random characters")
        if "*" in self.origins:
            problems.append("ALLOWED_ORIGINS must list real origins, not '*'")
        if self.api_token and len(self.api_token) < 24:
            problems.append("API_TOKEN, if set, must be at least 24 characters")
        if not self.providers_configured:
            problems.append(
                "GROQ_API_KEY, MONGO_URI and OPENAI_API_KEY (or EMBED_PROVIDER=local) are required"
            )
        return problems


@lru_cache
def get_settings() -> Settings:
    return Settings()
