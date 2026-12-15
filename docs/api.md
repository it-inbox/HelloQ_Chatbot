# HTTP API

Base URL: your server, e.g. `http://localhost:8000`. All JSON unless noted. Interactive docs from FastAPI are at `/docs` in development.

## Authentication

Every `/api/*` route except `/api/session` needs **one** of:

| Header | Who uses it |
|---|---|
| `X-Session-Token: <token>` | The website widget. Token comes from `POST /api/session` |
| `Authorization: Bearer <API_TOKEN>` | Your own backend or scripts. Only works if `API_TOKEN` is set |

A missing, expired, tampered or wrong token gives `401`.

## Endpoints

### `POST /api/session`
Issue a session token. No auth. Rate limited per IP.

Response `200`:
```json
{ "token": "v1.<sid>.<exp>.<sig>", "expires_in": 43200 }
```

### `POST /api/chat`
Ask a question.

Request:
```json
{ "message": "How do I hide my online status?",
  "image_data": "data:image/png;base64,iVBOR…" }
```
- `message`: 1 to 4000 characters. Required.
- `image_data`: optional data-URL; JPEG, PNG or WebP; ≤ 5 MB decoded. Content is checked by its first bytes, not the declared type.

Response `200`:
```json
{
  "answer": "Open **Settings → Privacy** …",
  "sources": [ { "type": "website", "title": "Privacy", "url": "https://thehelloq.com/help/privacy", "page": null } ],
  "recommended_video": { "id": "profile_settings", "title": "…", "url": "https://youtu.be/…",
                         "description": "", "video_id": "3qPbNs_jVpA", "score": null },
  "cached": false
}
```
- `sources[].type` is `website`, `document` or `web`.
- `recommended_video` is `null` when nothing matches.
- `cached: true` means the answer came from the answer cache.
- The chat history is stored server-side. Do **not** send it.

### `POST /api/chat/reset`
Forget this session's history. Response `204`, no body.

### `POST /api/transcribe`
Speech to text. `multipart/form-data` with a `file` field (audio). Response `200`: `{ "text": "…" }`. Non-audio content types give `415`. Rate limited per session.

### `POST /api/speak`
Text to speech. Request: `{ "text": "…" }` (1 to 3000 characters). Response `200` with `Content-Type: audio/wav`. Text that is empty after Markdown/URL stripping (for example only a code block) gives `400`.

### `GET /health`
Liveness: always `{"status":"ok"}` if the process is up. Use for Docker/Kubernetes liveness.

### `GET /ready`
`200` when providers (embedding model, MongoDB Atlas, Groq) are connected, otherwise `503` with the reason. Use for load-balancer readiness. While not ready, `/api/chat` returns `503`.

## Admin endpoints (dashboard)

Base path `/api/admin`. Everything except `login` needs `Authorization: Bearer <admin token>`. A visitor session token is **not** accepted here. If `ADMIN_PASSWORD_HASH` is not set, all of these return `503`.

### `POST /api/admin/login`
Request `{ "username": "admin", "password": "…" }`. Response `{ "token": "a1.<exp>.<sig>", "expires_in": 28800 }`. Wrong credentials give `401`; more than 5 attempts per minute per IP give `429`.

### `GET /api/admin/stats?days=7`
`days` 1 to 90. Response:

```json
{ "days": 7, "turns": 412, "conversations": 188,
  "outcomes": { "answered": 300, "no_info": 41, "smalltalk": 60, "blocked": 3, "budget": 0, "error": 8 },
  "answer_rate": 0.8798, "avg_latency_ms": 1850, "cache_rate": 0.12, "image_turns": 9,
  "per_day": [ { "date": "2026-11-03", "turns": 71, "no_info": 6 } ],
  "budget": { "used": 142, "cap": 3000 }, "ready": true, "max_upload_mb": 20 }
```
`answer_rate` and `avg_latency_ms` are `null` when there is no data. Days are UTC and all days in the range are present (zeros included).

### `GET /api/admin/conversations?skip=0&limit=25&outcome=&q=`
`limit` 1 to 100. `outcome` must be a known outcome (else `400`). `q` searches every question in the conversation (case-insensitive, literal text, max 100 characters). Response `{ "total": n, "items": [ { "conv_id", "started_at", "last_at", "first_question", "turns", "outcomes": {…}, "session" } ] }`, newest first.

### `GET /api/admin/conversations/{conv_id}`
`{ "conversation": {…}, "turns": [ { "turn_id", "ts", "question", "answer", "outcome", "top_score", "sources", "video_id", "cached", "has_image", "latency_ms" } ] }`. `404` for an unknown or malformed id.

### `GET /api/admin/unanswered?days=30&skip=0&limit=5`
`{ "total", "items": [ { "question", "count", "last_seen", "avg_top_score" } ] }`, most asked first. Only outcome `no_info`. `limit` 1 to 100 (default 5).

### `GET /api/admin/knowledge?skip=0&limit=5&kind=&q=`
Everything the bot knows, newest first: `{ "total", "items", "summary": { "website", "upload", "file", "chunks" }, "error" }`. Each item: `{ key, kind, id, prefix, title, location, status, error, pages, chunks, size_bytes, added }` where `kind` is `website` (a crawled page), `upload` (PDF uploaded in the dashboard) or `file` (PDF added by script). `kind` filters by type, `q` searches title and address, `summary` always counts everything. `400` for an unknown `kind`. If the vector store cannot be read, `error` explains it and only uploads are listed.

### `DELETE /api/admin/knowledge/sources/{prefix}`
Removes a website page or script-added PDF by its id prefix (such as `web-3fa91c0b22de-`, shown as `prefix` above). `204`; `404` for an unknown or malformed prefix; `409` if the prefix belongs to a dashboard upload (use `DELETE /documents/{id}`); `502` if the vector store could not be reached. Clears the answer cache.

### `GET /api/admin/documents`
List of `{ id, filename, title, status, size_bytes, pages, chunks, error, uploaded_at, updated_at }`, newest first. `status` is `queued`, `processing`, `done` or `failed`.

### `POST /api/admin/documents`
`multipart/form-data`: `file` (PDF) and optional `title` (max 150). Answers `202` with the new document (`status: "queued"`) and processes in the background; poll the list. Errors: `400` not a PDF (checked by content, not file name), `413` larger than `MAX_UPLOAD_MB`, `503` providers not connected.

### `DELETE /api/admin/documents/{id}`
`204`. Removes the vectors, then the record, then clears the answer cache. `409` while the document is still processing, `404` if unknown, `502` if the vector store could not be reached (nothing is deleted, retry).

### `GET /api/admin/me`
`{ "ok": true }` if the token is valid. Handy for scripts.

## Error codes

| Code | Meaning | Client should |
|---|---|---|
| 400 | Empty message, invalid image, nothing to speak | Show the message text from the response |
| 401 | Bad/expired token | Request a new session and retry once |
| 409 | Document still processing (admin) | Try again shortly |
| 413 | Request body too large (8 MB; PDF uploads: `MAX_UPLOAD_MB` + 1 MB) | Ask for a smaller file |
| 415 | Unsupported audio type | |
| 422 | Validation failed (length etc.) | |
| 429 | Rate limited. `Retry-After` header in seconds | Wait, then retry |
| 502 | Provider failure (LLM, vision, speech) | Show a friendly retry message |
| 503 | Not ready, or daily budget reached | Try later |

Error bodies follow FastAPI's `{ "detail": "…" }`.

## Rate limits (defaults)

| Rule | Subject | Limit |
|---|---|---|
| Session creation | IP | 10 / min |
| Chat | session | 15 / min |
| Chat | IP | 30 / min |
| Chat | IP | 300 / day |
| Voice (transcribe/speak) | session | 8 / min |
| LLM calls | whole service | 3000 / day |
| Admin login | IP | 5 / min |

All are environment variables; see [config.md](config.md). The IP comes from `X-Forwarded-For` when uvicorn runs with `--proxy-headers` behind a trusted proxy.

## CORS

Only `GET`, `POST` and `DELETE`, only origins in `ALLOWED_ORIGINS`, headers `Content-Type`, `Authorization`, `X-Session-Token`. The page is allowed in an `<iframe>` only on origins in `EMBED_ALLOWED_ORIGINS` (CSP `frame-ancestors`).

## Example with curl

```bash
TOKEN=$(curl -s -X POST localhost:8000/api/session | python -c "import sys,json;print(json.load(sys.stdin)['token'])")
curl -s localhost:8000/api/chat \
  -H "Content-Type: application/json" -H "X-Session-Token: $TOKEN" \
  -d '{"message":"How do I change my profile photo?"}'
```
