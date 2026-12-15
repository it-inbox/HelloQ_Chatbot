# HelloQ Support Assistant (v2)

A production-oriented RAG support chatbot for the HelloQ website, plus a single-page admin dashboard.

```
helloq-chatbot/
  backend/              FastAPI + LangGraph + Groq + MongoDB Atlas (database and vector search) + Redis
  frontend/dashboard/   React admin dashboard (stats, chats, unanswered questions, knowledge base, test chat button)
  frontend/chat/        the React chat used by the dashboard AND your website (one source, always the same)
  docs/                 detailed documentation (start at docs/README.md)
  docker-compose.yml    dashboard + backend + Redis (MongoDB is on Atlas, not in Docker)
```

| Part | What it does | URL (Docker Compose) |
|---|---|---|
| Dashboard | One page: key numbers, daily chart, unanswered questions, conversation history, a knowledge-base table (website pages and PDFs), and a round chat button for testing the bot | http://localhost:8080 |
| Backend API | Chat, voice, admin API, plus the standalone embeddable chat page for your website | http://localhost:8000 |

## How the chatbot works

```
Browser ──► POST /api/chat ──► rate limits + daily budget
                                   │
                                   ▼
             LangGraph:  check_input ─► retrieve ─┬─► generate ─► recommend ─► answer
                  │                               ├─► web_search (optional) ─┘
                  ▼                               └─► fallback ("I don't have that")
           blocked / small talk                              │
           (no LLM, no retrieval)          every turn is logged to MongoDB (masked) in the background
```

- **Evidence gate:** the bot only answers from the knowledge base when the best match scores ≥ `MIN_EVIDENCE_SCORE` (0.42). Weak matches never reach the model.
- **Guardrails:** prompt-injection blocking on input; on output, images are stripped and links limited to your own hosts.
- **Chat log:** every exchange is stored in MongoDB for analysis, with emails and phone numbers masked, and deleted automatically after `CHAT_LOG_RETENTION_DAYS` (90).
- **Knowledge base:** website pages (crawler script) and PDFs (script or dashboard upload) in MongoDB Atlas Vector Search.

## Quick start (local, without Docker)

Requires Python 3.12+ and Node 20+. You need a Groq key and a MongoDB Atlas cluster (the free tier is enough to start).

```bash
# --- backend ---
cd backend
python -m venv .venv
source .venv/bin/activate            # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt -r requirements-ingest.txt -r requirements-dev.txt
pip install -r requirements-nemo.txt   # optional: NeMo Guardrails (or set NEMO_MODE=off)
# Only for EMBED_PROVIDER=local (no OpenAI): pip install torch --index-url https://download.pytorch.org/whl/cpu && pip install -r requirements-local-embeddings.txt
playwright install chromium          # only for website ingestion

cp .env.example .env                 # Windows: copy .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"   # -> SESSION_SECRET
python -m scripts.hash_password      # -> ADMIN_PASSWORD_HASH (paste the whole line into .env)
# edit .env: GROQ_API_KEY, MONGO_URI (Atlas), SESSION_SECRET, ADMIN_PASSWORD_HASH

python -m scripts.ingest_website     # fill the knowledge base (or upload PDFs in the dashboard later)
uvicorn app.main:app --reload        # http://localhost:8000

# --- dashboard (second terminal) ---
cd frontend/dashboard
npm install
npm run dev                          # http://localhost:5173  (forwards /api to the backend)
```

### MongoDB Atlas setup (once)

1. Create a cluster at [cloud.mongodb.com](https://cloud.mongodb.com) (the free M0 tier supports vector search).
2. **Database Access:** add a database user with read/write access (and permission to create search indexes; "Atlas admin" or "readWriteAnyDatabase" on a dev cluster is enough).
3. **Network Access:** add the IP address of the machine or server that runs the backend.
4. **Connect > Drivers:** copy the connection string (`mongodb+srv://...`) into `MONGO_URI` in `backend/.env`.
5. Start the backend or run an ingestion script. It creates the `kb_chunks_v2` collection and the vector index `kb_vector_index_v2` itself (the vectors are OpenAI `text-embedding-3-small`, 1536 dimensions, so set `OPENAI_API_KEY` first). If you already had a knowledge base from an earlier version, copy it over with `python -m scripts.reembed_kb --from kb_chunks`. **The index takes about a minute to build**, and searches return nothing until it is ready.

Vector search works **only on Atlas**. A local or Docker MongoDB cannot run `$vectorSearch`, so there is no Mongo container in this project.

## Quick start (Docker)

```bash
cp backend/.env.example backend/.env
# fill in GROQ_API_KEY, MONGO_URI (Atlas connection string), SESSION_SECRET and ADMIN_PASSWORD_HASH
# (create the hash with:  docker compose run --rm app python -m scripts.hash_password)
docker compose up --build
# Dashboard: http://localhost:8080
```

## The dashboard

Sign in with `ADMIN_USERNAME` / your password. One page, top to bottom:

1. **Key numbers:** messages, conversations, answer rate, average response time, cache hits, today's AI calls vs. the daily cap.
2. **Messages per day** chart (handled vs. not answered).
3. **Questions the bot could not answer**, most asked first: your to-do list for new content.
4. **Conversations:** search, filter by result, open a full transcript.
5. **Knowledge base:** everything the bot knows in one table: website pages from the crawler, PDFs uploaded here and PDFs added by script, with chunk counts and dates. Upload a PDF, search, filter by source, remove an item.
6. **Test chat:** a small round button at the bottom right (the same button your website shows). It behaves like a website visitor, and its chats appear in the conversation list.

Questions, conversations and the knowledge base each show the newest 5 rows; choose 5, 10 or 20 rows per page and use Previous / Next.

Details: [docs/dashboard.md](docs/dashboard.md).

## Chat button on your website

Your React website uses the same chat component as the dashboard (`frontend/chat`, package `@helloq/chat`), so both always match. Visitors get a round chat button that opens and closes the chat in the original HelloQ design.

```jsx
import { ChatWidget } from "@helloq/chat";
import "@helloq/chat/style.css";

<ChatWidget apiBase="https://chat.thehelloq.com" />
```

Set `ALLOWED_ORIGINS=https://your-website.com` on the server. Install steps, options and the one-script-tag alternative for non-React sites: [docs/widget.md](docs/widget.md).

## Documentation

All in [`docs/`](docs/README.md): project, flow, AI pipeline, data stores (MongoDB Atlas, Redis), API, dashboard, security, ingestion, configuration, deployment, testing, glossary.

## Configuration

Everything is an environment variable; `backend/.env.example` documents each one.

| Group | Variables |
|---|---|
| Security | `SESSION_SECRET`, `API_TOKEN`, `ALLOWED_ORIGINS`, `EMBED_ALLOWED_ORIGINS` |
| Admin | `ADMIN_USERNAME`, `ADMIN_PASSWORD_HASH`, `ADMIN_TOKEN_TTL_SECONDS`, `MAX_UPLOAD_MB` |
| Database | `MONGO_URI`, `MONGO_DB`, `CHAT_LOG_RETENTION_DAYS` |
| Providers | `GROQ_*`, `ATLAS_*`, `EMBED_PROVIDER`, `EMBED_MODEL`, `EMBED_DIM`, `OPENAI_API_KEY`, `NEMO_*` |
| Retrieval | `RETRIEVAL_TOP_K`, `MIN_EVIDENCE_SCORE`, `MIN_CONTEXT_SCORE` |
| Abuse control | `RATE_*`, `DAILY_LLM_MESSAGE_CAP` |
| State | `REDIS_URL`, `HISTORY_*`, `ANSWER_CACHE_TTL_SECONDS` |
| Web fallback | `WEB_FALLBACK_ENABLED`, `TAVILY_API_KEY`, `WEB_INCLUDE_DOMAINS` |

In production (`APP_ENV=production`) the backend **refuses to start** with a weak secret, wildcard CORS or missing provider keys.

## API summary

Visitors (header `X-Session-Token`, from `POST /api/session`): `POST /api/chat`, `POST /api/chat/reset`, `POST /api/transcribe`, `POST /api/speak`.
Admins (header `Authorization: Bearer <token>`, from `POST /api/admin/login`): `GET /api/admin/stats`, `/conversations`, `/conversations/{id}`, `/unanswered`, `/knowledge`, `/documents`, `POST /api/admin/documents`, `DELETE /api/admin/documents/{id}`, `DELETE /api/admin/knowledge/sources/{prefix}`.
Health: `GET /health`, `GET /ready`. Full reference: [docs/api.md](docs/api.md).

## Testing

```bash
cd backend && pytest && npm test && ruff check .      # Python + renderer tests + lint
cd frontend/chat && npm test && cd ../dashboard && npm test   # shared chat + dashboard helpers
```

Tests need no API keys or network. `backend/tests/test_api.py` is skipped automatically if FastAPI is not installed.

## Migrating from the demo

1. **Pinecone is no longer used and nothing is migrated.** The old index contained medical-content chunks and unstable IDs anyway.
2. Re-run `scripts.ingest_website` and upload your PDFs again; they are written to Atlas.
3. Set `SESSION_SECRET` and `ADMIN_PASSWORD_HASH`. Remove `API_TOKEN` from any client-side code.
4. Check the Groq model ids in `.env.example` against your Groq console.

## Verification status (please read)

Passing here: 118 backend tests (logic, guardrails, limits, storage, admin auth, PDF job, crawler against a real headless browser), 37 frontend tests, lint, and a syntax and import check of every React file.

**Never run:** the FastAPI app and its routes (including all admin routes and `test_api.py`), the MongoDB code against a real Atlas cluster (chat log and `$vectorSearch`, including index creation and the score conversion), live calls to Groq/Tavily/LangGraph, the React app in a browser (it has not even been built, because package downloads were blocked in the build environment), and the Docker images and Compose file. Run the tests with dependencies installed, then the manual smoke test in [docs/deployment.md](docs/deployment.md#go-live-checklist), before going live.

Also open: dependencies are not pinned (commit a lockfile for each of `backend`, `frontend/chat` and `frontend/dashboard`), there is no CAPTCHA on session creation, and replies are not streamed.
