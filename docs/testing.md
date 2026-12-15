# Testing

## Run

```bash
pip install -r requirements.txt -r requirements-dev.txt   # full set, includes FastAPI route tests
pytest                    # Python tests
npm test                  # markdown renderer tests (Node 20+, no packages needed)
ruff check .              # lint
```

Tests need **no API keys and no network**. Provider SDKs are imported lazily and replaced by fakes.

## What is tested

| File | Covers |
|---|---|
| `tests/test_security.py` | Session tokens: round trip, expiry, tampering, wrong secret, garbage input |
| `tests/test_kv_and_limits.py` | Memory store expiry and size cap, rate limiter windows, daily budget, Redis-outage fallback and recovery, history trimming and bad data, answer cache and invalidation |
| `tests/test_guardrails.py` | Injection patterns (including zero-width character evasion), normal questions that must **not** be blocked, link allow-list, image stripping, length cap |
| `tests/test_chunking.py` | Size limits, overlap, word boundaries, huge tokens, determinism, argument validation |
| `tests/test_eval_cases.py` + `tests/eval/safety_cases.json` | The safety list: attacks never reach the model, fixed replies for refunds, minors, self-harm, medical and privacy, ordinary questions not blocked, small talk, risky model answers replaced, known gaps (xfail) |
| `tests/test_v13_fixes.py` | Rule-extraction blocking, refund/minor/medical/privacy replies, unsupported-claim guard, marker and tag stripping, fallback wording, "hlo" and "plz help" |
| `tests/test_agent.py` | Routing, small talk, blocked input skipping retrieval, follow-up query building, answer/fallback/web/budget/empty-reply paths, source labelling, prompt tag defanging, legacy metadata |
| `tests/test_services.py` | Image magic-byte validation, WAV joining, TTS splitting, YouTube URL validation, video matching (whole words, cached embeddings), indexing with stable IDs and stale removal |
| `tests/test_crawler.py` | URL normalisation, sitemap parsing, and an end-to-end crawl of a local site in real headless Chromium (skipped if no browser) |
| `tests/test_storage.py` | PII masking, UTC day ranges, stats (answer rate, cache rate, latency, per-day), conversation list/search/filter/detail, unanswered grouping, memory cap, document lifecycle, conversation ids, recorder never raising |
| `tests/test_admin_and_pdf.py` | Password hashing, admin tokens (expiry, tampering, not interchangeable with visitor tokens), PDF chunking, the background ingestion job (success, scanned PDF, too many pages, hidden internal errors, file cleanup) |
| `tests/test_api.py` | FastAPI routes with a fake pipeline: auth, rate limiting, history, caching, reset, image path, voice, readiness, production config checks. **Skipped if FastAPI is not installed** |
| `frontend/dashboard/tests/` | Formatting helpers (percent, time-ago, file size, outcomes) and the page-size / range wording for the tables |
| `tests/test_knowledge.py` | The knowledge table: merging uploads with website pages and script PDFs, newest first with undated last, filter and search, summary counts, prefix safety |
| `frontend/chat/tests/` | The shared chat: Markdown parser incl. tables and no raw HTML/images, API client (sessions, retry on 401, errors, readiness), link/video/image checks |
| `tests/js/markdown.test.mjs` | The plain page's parser: safe URL rules, inline and block parsing, tables, no raw HTML or images |

## How the fakes work

`tests/conftest.py` provides `FakeRetriever`, `FakeLLM`, `FakeWeb`, `FakeBudget`, `FakeVideos` and a `make_deps()` fixture. Because agent nodes depend on the small interfaces in `app/agent/deps.py`, you can test the whole pipeline logic by choosing what the fake retriever returns, and inspect exactly what prompt the fake LLM received. The tests in `test_agent.py` run the nodes in the same order the graph does, without needing LangGraph installed.

## Adding a test

1. Put pure logic in a function and test it directly.
2. For a pipeline behaviour, build deps with `make_deps(passages=[passage(0.8)], llm=FakeLLM(reply="…"))`, call `make_nodes(deps)`, run the nodes, assert on `state["outcome"]`, `state["answer"]` and what the fake LLM recorded.
3. For an HTTP behaviour, use `make_client()` in `tests/test_api.py`.

## What has and has not been verified

When the project was built the environment could not install packages from PyPI or npm. So:

**Run and passing in that environment** (118 Python tests, 10 + 18 + 9 Node tests, lint clean, and a Babel syntax plus import check of every React file):
everything in the table above except `test_api.py`, including the crawler against a real headless browser.

**Written but never executed:**
- `tests/test_api.py` (FastAPI routes), because FastAPI could not be installed.
- The FastAPI application as a whole, including middleware, CORS, static files and the CSP header.
- Real calls to Groq, Tavily and LangGraph and Atlas `$vectorSearch` (`services/llm.py`, `services/vector_store.py`, `services/web_search.py`, `agent/graph.py`). They were written to the providers' documented APIs and kept thin, but behaviour such as parameter names for a given model, TTS response handling, the exact Atlas score scale and index-creation permissions is unconfirmed. `tests/test_vector_store.py` covers the adapter against a fake collection only.
- Redis behaviour against a real Redis (only the in-memory and fake-failure paths are tested).
- `Dockerfile`, `docker-compose.yml` and the CI workflow.
- `MongoRepo` against a real MongoDB (the aggregation pipelines and index creation are untested; `MemoryRepo`, which has the same interface, is what the tests cover).
- The admin routes and the upload/delete flow end to end (`test_api.py` has tests for them, skipped here).
- The React dashboard and shared chat were bundled with esbuild and opened in headless Chromium with a mocked API (see [widget.md](widget.md#tested)): they render and the chat works. **Not run:** the Vite dev server and `vite build` (npm was blocked, so Vite itself was never installed), against the real backend, in Safari or Firefox, or with a real camera or microphone.
- `package-lock.json` / pinned versions: none yet.
- The standalone widget page was tested in headless Chromium against a stand-in server, not the real FastAPI app.

**Do this first on your machine:**
1. `cd backend`, `pip install` everything, then `pytest`. Fix any failure in `test_api.py` first; those exercise the glue.
   Then `cd frontend/dashboard && npm install && npm run build` and `cd ../chat && npm install && npm run build`: fix any build error before anything else on the frontend.
2. Set real keys in `.env`, run `python -m scripts.ingest_website --dry-run`, then ingest.
3. `uvicorn app.main:app`, open `/` and the dashboard (`npm run dev`), sign in, and run the manual smoke test from [deployment.md](deployment.md#go-live-checklist).
4. Watch the log line for `top_score` values to see whether the thresholds fit your content.

## Not covered by any automated test

Answer quality (needs the golden set and human review), load and latency, browser rendering and accessibility, voice recording across browsers, behaviour under real provider outages and rate limits.
