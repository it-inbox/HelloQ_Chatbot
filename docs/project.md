# Project overview

## What it is

The **HelloQ Support Assistant** is a chatbot for the HelloQ website. A visitor asks a question in text, by voice, or with a screenshot. The bot answers **only from HelloQ's own content** (website pages and documents you index), shows where the answer came from, and may suggest a tutorial video.

It is a *RAG* system (retrieval-augmented generation): instead of letting the language model answer from memory, the app first finds relevant passages, then asks the model to answer using only those passages. See [glossary.md](glossary.md).

## Goals

1. Accurate answers grounded in official content. No invented features, prices or links.
2. Safe to expose publicly: bounded cost, abuse limits, no secrets in the browser.
3. Easy to change: providers, prompts and thresholds are each in one place.
4. Testable without API keys.

## Non-goals (today)

- Not a general-purpose assistant. Off-topic questions are politely declined.
- No user accounts or personalisation. A visitor is an anonymous signed session.
- No human hand-off, ticketing or live chat.
- No streaming responses (see [Roadmap](#roadmap)). The admin dashboard is deliberately small: one page, one shared admin login.

## Features

| Feature | Where |
|---|---|
| Text Q&A with sources | `app/api/chat.py`, `app/agent/` |
| Screenshot questions (JPEG/PNG/WebP, 5 MB) | `app/services/images.py`, `app/services/llm.py` |
| Voice input (speech to text) and spoken replies (text to speech) | `app/api/voice.py`, `app/services/audio.py` |
| Tutorial video suggestion | `app/services/videos.py`, `app/content/videos.json` |
| Small talk without LLM cost | `app/agent/smalltalk.py` |
| Optional web fallback (Tavily), off by default | `app/services/web_search.py` |
| Embeddable chat page | `app/web/` |
| Chat log for analysis (masked, auto-deleted) | `app/storage/` |
| Admin dashboard: stats, conversations, unanswered questions, PDF upload, test chat | `frontend/dashboard/`, `app/api/admin.py` |
| Chat button for your website (open/close), same UI as the dashboard's test chat | `frontend/chat/` (React), `backend/app/web/` (script-tag version) |

## Tech stack

| Layer | Choice | Why |
|---|---|---|
| API | FastAPI + uvicorn | Typed, fast, easy to test |
| Orchestration | LangGraph | Explicit graph of steps with conditional routing |
| Chat / vision / speech | Groq (`gpt-oss`, vision model, Whisper, Orpheus TTS) | One provider, low latency |
| Embeddings | OpenAI `text-embedding-3-small` (1536-dim); a local sentence-transformers model is still selectable | Multilingual, no model in the container; a small per-call cost and an OpenAI dependency |
| Vector database | MongoDB Atlas Vector Search (cosine) | Same cluster as the chat log; one database to run |
| Database | MongoDB Atlas | Chat log, uploaded-document records and the knowledge base |
| Admin UI | React 18 + Vite | One small single-page dashboard, no UI kit |
| Shared state | Redis (optional) with in-memory fallback | Rate limits and history must be shared across workers |
| Web fallback | Tavily (optional) | Only used when the knowledge base has no answer |
| Crawler | Playwright | Handles JavaScript-rendered pages |
| Tracing | LangSmith (optional) | Debug a single request end to end |
| Frontend | Plain HTML/CSS/JS modules | No build step, small, safe rendering |
| Packaging | Docker, Docker Compose, GitHub Actions | Reproducible runs and CI |

## Module map

```
helloq-chatbot/
  backend/         everything below (paths in these docs are relative to backend/)
  frontend/dashboard/   React admin dashboard (see dashboard.md)
  frontend/chat/        the React chat used by the dashboard AND your website (see widget.md)
  docs/  docker-compose.yml  .github/workflows/ci.yml

backend/
  app/
    main.py        create_app(): middleware, routers, static files
    config.py      Settings (env vars) and production safety checks
    container.py   builds shared services once at start-up
    domain.py      Passage and WebResult data types
    api/           HTTP layer only: validation, auth, rate limits, response shape (chat, voice, session, admin)
    admin/         admin password hashing and admin tokens
    storage/       chat log + documents: MongoDB and in-memory implementations, PII masking
    agent/         the AI pipeline (nodes, routing, prompts, small talk, sources)
    guardrails/    input checks and output sanitising
    services/      adapters to outside systems (Groq, Atlas vector store, Tavily, embeddings)
    infra/         key-value store, rate limiter, history, answer cache, session tokens
    ingestion/     crawler, chunker, PDF reader, indexing
    web/           the standalone chat page (for embedding in your website)
  scripts/         command-line tools: ingest_website, ingest_pdf, eval_retrieval, hash_password
```

**Dependency direction** (nothing points upward):
`api → agent → services/guardrails/infra/storage → domain`.
Agent nodes depend on small interfaces in `agent/deps.py`, not on Groq or Atlas directly. That is why the tests can use simple fakes.

## Design decisions worth knowing

- **Provider SDKs are imported lazily** so pure logic can be tested without installing them.
- **The server owns conversation history.** The browser sends only the new message. A client cannot forge earlier turns.
- **Answers are only cached for the first turn of a text-only conversation**, because later turns depend on history.
- **Node names are `generate` and `web_search`**, not `answer`/`web`, because LangGraph forbids a node name equal to a state key.
- **Production refuses to start** with a weak session secret, wildcard CORS or missing provider keys, instead of running insecurely.

## Roadmap

Not built yet: response streaming, hybrid search or a reranker, CAPTCHA on session creation, per-admin accounts, CSV export and visitor feedback buttons, scheduled re-ingestion, pinned dependency lockfile.

## Customising for another site

1. Change `BRAND` and `SYSTEM_PROMPT` in `app/agent/prompts.py`.
2. Set `ALLOWED_LINK_HOSTS` and the start URL for ingestion.
3. Replace `app/content/videos.json` (or empty it).
4. Replace the logo and colours in `app/web/static/`.
5. Use a new `ATLAS_VECTOR_COLLECTION` / `ATLAS_VECTOR_INDEX` and re-ingest.
