# Configuration

All settings are environment variables, read from the process or a `.env` file (copy `.env.example`). They are parsed and validated in `app/config.py`. Defaults below match `.env.example`.

## Must set

| Variable | Why |
|---|---|
| `GROQ_API_KEY` | Chat, vision, speech |
| `MONGO_URI` | MongoDB Atlas connection string: chat log, documents and the knowledge base |
| `SESSION_SECRET` | Signs session tokens. Generate: `python -c "import secrets; print(secrets.token_urlsafe(48))"` |

## Application

| Variable | Default | Notes |
|---|---|---|
| `APP_ENV` | `development` | `production` turns on strict start-up checks and HSTS |
| `LOG_LEVEL` | `INFO` | |
| `LOG_QUESTIONS` | `false` | Logs the first 120 characters of each question. Privacy risk |
| `USE_SYSTEM_TRUSTSTORE` | `true` | Use the OS certificate store (helps behind corporate proxies) |

## Access control

| Variable | Default | Notes |
|---|---|---|
| `ALLOWED_ORIGINS` | localhost:8000 | Comma-separated CORS origins. `*` is refused in production |
| `EMBED_ALLOWED_ORIGINS` | empty | Sites allowed to embed the chat in an iframe |
| `SESSION_TTL_SECONDS` | `43200` | Token lifetime (12 h) |
| `API_TOKEN` | empty | Optional bearer token for server-to-server calls. Empty disables it. Min length enforced in production |
| `ALLOWED_LINK_HOSTS` | `thehelloq.com,www.thehelloq.com` | The only hosts answers may link to |

## Shared state

| Variable | Default | Notes |
|---|---|---|
| `REDIS_URL` | `redis://localhost:6379/0` | Empty = in-memory (dev only). In Docker Compose it points at the `redis` service |
| `REDIS_PREFIX` | `helloq:` | Namespace for keys |
| `HISTORY_TTL_SECONDS` | `1800` | Conversation memory lifetime |
| `HISTORY_MAX_MESSAGES` | `12` | Stored messages per session |
| `ANSWER_CACHE_TTL_SECONDS` | `3600` | `0` disables caching |

## MongoDB

| Variable | Default | Notes |
|---|---|---|
| `MONGO_URI` | empty | Atlas connection string, e.g. `mongodb+srv://user:pass@cluster.mongodb.net`. Required for the knowledge base. If the chat log cannot connect in development it falls back to memory |
| `MONGO_DB` | `helloq` | Database name |
| `CHAT_LOG_RETENTION_DAYS` | `90` | MongoDB deletes older chats itself. `0` keeps them forever |

## Admin dashboard

| Variable | Default | Notes |
|---|---|---|
| `ADMIN_USERNAME` | `admin` | |
| `ADMIN_PASSWORD_HASH` | empty | Create with `python -m scripts.hash_password`. Keep the single quotes. Empty disables the dashboard login |
| `ADMIN_TOKEN_TTL_SECONDS` | `28800` | Sign-in lifetime (8 h) |
| `MAX_UPLOAD_MB` | `20` | Largest PDF accepted from the dashboard. nginx in `frontend/dashboard/nginx.conf` also caps uploads at 25 MB, so raise `client_max_body_size` too if you go above 24 |

## Groq

| Variable | Default |
|---|---|
| `GROQ_CHAT_MODEL` | `openai/gpt-oss-20b` |
| `GROQ_VISION_MODEL` | `qwen/qwen3.8-27b` |
| `GROQ_STT_MODEL` | `whisper-large-v3-turbo` |
| `GROQ_TTS_MODEL` | `canopylabs/orpheus-v1-english` |
| `GROQ_TTS_VOICE` | `austin` |
| `GROQ_REASONING_EFFORT` | `low` (`low`/`medium`/`high`: higher is slower and costlier) |
| `GROQ_MAX_ANSWER_TOKENS` | `1024` |
| `GROQ_TIMEOUT_SECONDS` | `45` |

Check these names against your Groq console: hosted model lists change.

## Atlas Vector Search and embeddings

| Variable | Default | Notes |
|---|---|---|
| `ATLAS_VECTOR_COLLECTION` | `kb_chunks_v2` | Collection that holds the chunks and their embeddings |
| `ATLAS_VECTOR_INDEX` | `kb_vector_index_v2` | Vector search index name. Use a new name (and collection) when changing embedding model |
| `ATLAS_CREATE_INDEX` | `true` | Create the index if missing (takes about a minute to build). Set `false` if you create it in the Atlas UI |
| `ATLAS_NUM_CANDIDATES` | `150` | Candidates Atlas examines per search (10 to 10000). Higher is more accurate and slower |
| `EMBED_PROVIDER` | `openai` | `openai` or `local`. See [embeddings.md](embeddings.md) |
| `EMBED_MODEL` | `text-embedding-3-small` | Changing it needs a new collection and index and a re-embed |
| `EMBED_DIM` | `1536` | Must equal the model's output size (local MiniLM = 384) |
| `OPENAI_API_KEY` | empty | Required with `EMBED_PROVIDER=openai`. Environment or secret manager only |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | Any OpenAI-compatible embeddings endpoint |
| `CHAT_PROVIDER` | `openai` | `openai` = OpenAI answers first, Groq is the backup (used if OpenAI errors, times out or returns nothing). `groq` = Groq only. Without `OPENAI_API_KEY` it is Groq only. Vision, speech and NeMo always use Groq |
| `OPENAI_CHAT_MODEL` | `gpt-6-luna` | OpenAI chat model |
| `OPENAI_MAX_ANSWER_TOKENS` | `1024` | Reply length limit |
| `OPENAI_CHAT_TIMEOUT_SECONDS` | `20` | Wait this long before switching to Groq |
| `EMBED_TIMEOUT_SECONDS` | `15` | Per embeddings request |
| `NEMO_MODE` | `log` | `off`, `log` (background, only logged) or `enforce`. See [nemo-guardrails.md](nemo-guardrails.md) |
| `NEMO_INPUT_RAIL` / `NEMO_OUTPUT_RAIL` | `true` | Which NeMo checks run |
| `NEMO_MODEL` | empty | Groq model for the checks. Empty = `GROQ_CHAT_MODEL` |
| `NEMO_BASE_URL` | `https://api.groq.com/openai/v1` | Groq's OpenAI-compatible endpoint |
| `NEMO_TIMEOUT_SECONDS` | `6` | `enforce` mode: a slower check is skipped (fails open) |

## Retrieval (tune with the eval script)

| Variable | Default | Effect |
|---|---|---|
| `RETRIEVAL_TOP_K` | `5` | Passages fetched per question |
| `MIN_EVIDENCE_SCORE` | `0.42` | Raise to answer less often but more safely; lower to answer more often |
| `MIN_CONTEXT_SCORE` | `0.30` | Raise to send less noise to the model |
| `VIDEO_MIN_SCORE` | `0.55` | Question-to-video similarity needed to show a video. Higher = fewer, more relevant videos |
| `VIDEO_KEYWORD_MIN_SCORE` | `0.35` | Lower bar when a catalogue keyword also matches the question |
| `VIDEO_ANSWER_MIN_SCORE` | `0.30` | The answer must be about the video too |
| `MIN_SUPPORT_RATIO` | `0.55` | Answers where less than this share of the words comes from the knowledge base are dropped as ungrounded. Lower it if good answers disappear, raise it for stricter grounding |

## Web fallback

| Variable | Default | Notes |
|---|---|---|
| `WEB_FALLBACK_ENABLED` | `false` | Also needs `TAVILY_API_KEY` |
| `TAVILY_API_KEY` | empty | |
| `WEB_INCLUDE_DOMAINS` | empty | Comma-separated allow-list of domains to search. Strongly recommended if enabled |

## Abuse control

| Variable | Default |
|---|---|
| `RATE_SESSION_CREATES_PER_IP_MINUTE` | `10` |
| `RATE_CHAT_PER_SESSION_MINUTE` | `15` |
| `RATE_CHAT_PER_IP_MINUTE` | `30` |
| `RATE_CHAT_PER_IP_DAY` | `300` |
| `RATE_VOICE_PER_SESSION_MINUTE` | `8` |
| `RATE_ADMIN_LOGIN_PER_IP_MINUTE` | `5` |
| `DAILY_LLM_MESSAGE_CAP` | `3000` (`0` = unlimited) |

Note the IP limits can affect many people behind one office or mobile-carrier address. Raise them if real users get 429s.

## Tracing (optional)

`LANGSMITH_TRACING`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT`, `LANGSMITH_ENDPOINT`. When tracing is on, **message text is sent to LangSmith**. Treat it as another data processor.

## Production checks

With `APP_ENV=production` the app exits at start-up if any of these fail (`Settings.production_problems()`): `SESSION_SECRET` shorter than 32 characters, wildcard in `ALLOWED_ORIGINS`, missing `GROQ_API_KEY` or `MONGO_URI`, weak `API_TOKEN` if set.

## Docker Compose notes

`.env.example` keeps comments on their own lines because Compose does not strip inline `# comments` the way `python-dotenv` does. Keep that style when you edit it.

## Where to change things that are not env vars

| What | File |
|---|---|
| Brand name, system prompt, canned messages | `app/agent/prompts.py` |
| Small-talk patterns | `app/agent/smalltalk.py` |
| Injection patterns | `app/guardrails/input.py` |
| Chunk size and overlap | `app/ingestion/chunking.py` |
| TTS chunk limits | `app/services/audio.py` |
| Image size limit | `app/services/images.py` |
| Tutorial videos | `app/content/videos.json` |
| Colours, layout | `app/web/static/css/styles.css` |
