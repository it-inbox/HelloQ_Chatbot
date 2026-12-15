# Deployment

> The Docker image and Compose file have **not been built or run** yet (the build environment had no access to package registries). Expect to fix small things on the first build, and run the checklist at the bottom.

## Architecture in production

```
Internet ─► HTTPS reverse proxy / load balancer ─► app container(s) ─► Groq, MongoDB Atlas, (Tavily)
                                                        │
                                                        └─► Redis
```

## Local with Docker Compose

```bash
cp backend/.env.example backend/.env     # fill GROQ_API_KEY, MONGO_URI, SESSION_SECRET, ADMIN_PASSWORD_HASH
docker compose run --rm app python -m scripts.hash_password   # prints the ADMIN_PASSWORD_HASH line to paste
docker compose up --build
# Dashboard + test chat: http://localhost:8080     Embeddable chat page and API: http://localhost:8000
```

Compose starts three containers: `dashboard` (nginx serving the React build and forwarding `/api/` to the backend), `app` (the backend) and `redis`. It sets `REDIS_URL` for you. **MongoDB is not in Docker**: `MONGO_URI` in `backend/.env` points to your Atlas cluster, and the server's IP must be on the Atlas Network Access list. Redis is not published to the host.

The hash contains `$` characters: keep the single quotes the script prints around it in `.env`.

Ingest website content from your machine (not the container), using the same `.env`, or upload PDFs in the dashboard:

```bash
cd backend && python -m scripts.ingest_website
```

To invalidate the answer cache in the Compose Redis from the host, `REDIS_URL` must reach it (publish the Redis port or run the script inside a container on the Compose network).

## Dashboard image (`frontend/dashboard/Dockerfile`, built from the `frontend/` folder so it can include `frontend/chat/`)

Two stages: Node builds the React app (`npm run build`), then `nginx-unprivileged` serves it on port 8080 with a strict Content-Security-Policy and proxies `/api/`, `/health` and `/ready` to `http://app:8000`. nginx **overwrites** `X-Forwarded-For` with the connecting address so visitors cannot fake the IP that feeds the rate limits. If you put another proxy or load balancer in front of it, switch to nginx's `real_ip` module so limits see the real visitor. Commit a `package-lock.json` (run `npm install` once); the Dockerfile uses `npm ci` when it exists.

## MongoDB in production

Use MongoDB Atlas (vector search needs it), set `MONGO_URI` in `backend/.env`, add the server IP in Network Access, and enable backups. Start-up creates the indexes, including the retention TTL, and fails fast in production if the database cannot be reached.

## Backend image (`backend/Dockerfile`)

- `python:3.12-slim`, CPU-only PyTorch (much smaller than the CUDA build).
- The embedding model is downloaded **at build time** so the first request is not slow and start-up needs no internet access to Hugging Face.
- Runs as a non-root user (uid 10001).
- `HEALTHCHECK` calls `/health`.
- Start command: `uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers ${WEB_CONCURRENCY:-1} --proxy-headers`.

Ingestion (Playwright, PDF libraries) is **not** in the runtime image; it is a separate set of requirements (`requirements-ingest.txt`) to keep the image small.

## Sizing

- Each worker loads its own copy of the embedding model (~300 MB RAM). Start with **1 worker** and scale by adding containers rather than workers.
- Memory: plan for roughly 1 GB per container.
- CPU: embedding a short query is fast (tens of milliseconds); most latency is the LLM call.
- Redis: tiny; any managed Redis works.

## Environment

Set `APP_ENV=production`. Then set a real `SESSION_SECRET`, exact `ALLOWED_ORIGINS`, `EMBED_ALLOWED_ORIGINS`, `REDIS_URL`, and keys. The app will refuse to start otherwise, which is deliberate.

## Reverse proxy

Terminate TLS in front of the app (Caddy, Nginx, a cloud load balancer). Requirements:

- Forward `X-Forwarded-For` and `X-Forwarded-Proto`; **overwrite** any value sent by the client so it cannot be spoofed.
- Allow request bodies of at least 8 MB (images) and audio uploads.
- Do not buffer or time out too aggressively: LLM calls can take 10 to 45 s (`GROQ_TIMEOUT_SECONDS`).
- Optionally add a WAF or Cloudflare rate limit in front for volumetric abuse.

Minimal Caddy example:

```
chat.example.com {
    reverse_proxy app:8000
}
```

## Embedding in your website

```html
<iframe src="https://chat.example.com/" title="HelloQ support"
        style="border:0;width:400px;height:640px"></iframe>
```

Add `https://www.yoursite.com` to `EMBED_ALLOWED_ORIGINS`. If the page on your site calls the API directly instead of using the iframe, add that origin to `ALLOWED_ORIGINS`.

## CI

`.github/workflows/ci.yml` has two jobs. `backend`: installs the lightweight dependencies, runs `ruff check`, `pytest` (FastAPI route tests run because FastAPI is installed there) and the renderer's Node tests. `dashboard`: runs its Node tests, `npm install` and `npm run build`, which will be the first real build of the React app. `chat`: runs the shared chat's Node tests, then `npm install` and `npm run build`. Neither builds the Docker images or calls any provider.

## Zero-downtime and rollbacks

The app is stateless apart from Redis and Atlas, so rolling updates are safe: run the new version, wait for `/ready` to return 200, then shift traffic. Sessions survive restarts because tokens are signed, not stored. Changing `SESSION_SECRET` logs everyone out silently.

If you change the **embedding model**: use a new `ATLAS_VECTOR_COLLECTION` and `ATLAS_VECTOR_INDEX`, then either ingest again or run `python -m scripts.reembed_kb --from <old collection>`, and switch `EMBED_PROVIDER`/`EMBED_MODEL`/`EMBED_DIM` together. Keep the old collection until you are happy. Details: [embeddings.md](embeddings.md).

The image no longer contains PyTorch or a model by default (OpenAI embeddings need none). Build with `--build-arg EMBED_PROVIDER=local` to bake a local model in, and with `--build-arg INSTALL_NEMO=false` to leave NeMo Guardrails out. `OPENAI_API_KEY` must be set in the environment (never in an image or a committed file).

## Monitoring

Each chat request logs one line:

```
chat session=<hash> outcome=answered top_score=0.71 sources=2 image=False ms=1834
```

Useful things to watch:
- share of `no_info` (content gaps or thresholds too strict);
- `429` counts (limits too tight, or abuse);
- `502` counts (provider trouble);
- `budget` outcomes (cap reached);
- latency (`ms`).

Use `/ready` for readiness probes and `/health` for liveness. LangSmith gives a per-request trace if enabled.

## Go-live checklist

- [ ] `docker compose up --build` works; `/ready` returns 200; the dashboard opens and you can sign in
- [ ] Atlas backups are on and the server IP is on the Network Access list; a chat appears in the dashboard's conversation list
- [ ] Upload a small text PDF in the dashboard: it reaches Ready and the bot can answer from it; delete it and confirm it no longer does
- [ ] The dashboard is reachable only by people who should see chats (VPN / IP allow-list), and uploads are limited at the proxy
- [ ] `.env` has production values; `APP_ENV=production`; secrets are not in git
- [ ] Atlas vector index shows as Active in the Atlas UI; ingestion ran; `eval_retrieval` looks sensible (it also confirms the score scale, see [db.md](db.md#score-scale))
- [ ] Redis reachable and persistent enough for your needs
- [ ] HTTPS in front; `X-Forwarded-For` set by your proxy
- [ ] `ALLOWED_ORIGINS` / `EMBED_ALLOWED_ORIGINS` are exact
- [ ] Manual smoke test: text question, off-topic question, injection attempt, screenshot, voice in, voice out, "New chat"
- [ ] Rate-limit test: confirm a 429 appears and the widget shows a friendly message
- [ ] Daily cap set to a number you are comfortable paying for
- [ ] Provider dashboards have spend alerts
- [ ] Privacy notice updated; decision made about logging questions
- [ ] Someone owns re-ingestion when the website changes
