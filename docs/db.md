# Data stores

Data lives in five places. **MongoDB Atlas** holds the chat log, the uploaded-document records and the searchable knowledge base (vectors); **Redis** holds short-lived state. Paths below are relative to `backend/`.

| Store | Holds | Durable? | Code |
|---|---|---|---|
| MongoDB | Chat log for analysis (`turns`, `conversations`) and uploaded documents (`documents`) | Yes (chats auto-deleted after the retention period) | `app/storage/` |
| MongoDB Atlas `kb_chunks_v2` | The knowledge base (embeddings + text), searched with Atlas Vector Search | Yes | `app/services/vector_store.py` |
| Redis (or process memory) | Sessions' history, rate counters, daily budget, answer cache | Short-lived by design | `app/infra/` |
| Files in the repo | Video catalogue, golden eval questions, local PDFs | Yes (git) | `app/content/`, `evals/`, `data/` |
| Browser memory | Session token, current conversation view | No | `app/web/static/js/` |

## 0. MongoDB: chat log and documents

Hosted on MongoDB Atlas (cloud), not in Docker. The app talks to it only through the `ChatRepository` interface (`app/storage/repository.py`): `MongoRepo` for production, `MemoryRepo` for tests and local development. Set `MONGO_URI` to enable it; `MONGO_DB` (default `helloq`) names the database.

### Collections

**`turns`**: one document per question/answer exchange. This is the analysis data.

| Field | Meaning |
|---|---|
| `turn_id`, `conv_id` | Unique id; the conversation it belongs to (32 hex characters) |
| `ts` | When it happened (UTC date). Has the TTL index |
| `session` | 10-character hash of the visitor session, never the real id |
| `question`, `answer` | Text with emails and phone/card-like numbers replaced by `[email]` / `[number]`; question cut at 1000 characters, answer at 4000 |
| `question_key` | Lower-cased, whitespace-collapsed question, used to group repeats |
| `outcome` | `answered`, `web_answered`, `contextual_answered`, `no_info`, `smalltalk`, `blocked`, `budget`, `error` |
| `top_score` | Best similarity score found (0 to 1). Shows how close the knowledge base was |
| `sources` | Up to 10 of `{type, title, url, page}` |
| `video_id`, `cached`, `has_image`, `latency_ms` | Suggested video id, served from cache, a screenshot was attached (the image itself is **not** stored), total time |

**`conversations`**: one document per conversation (`_id` = `conv_id`), updated on every turn so the dashboard list is fast: `started_at`, `last_at`, `first_question`, `turns`, `outcomes` (count per outcome), `session`.

**`documents`**: one per PDF uploaded in the dashboard (`_id` = `id`): `filename`, `title`, `status` (`queued` → `processing` → `done` or `failed`), `size_bytes`, `pages`, `chunks`, `error`, `uploaded_at`, `updated_at`. The file itself is not kept; only its chunks and vectors in `kb_chunks`.

### Indexes and retention

- TTL index on `turns.ts` and `conversations.last_at`: MongoDB deletes chats after `CHAT_LOG_RETENTION_DAYS` (default 90; `0` keeps them forever and uses plain indexes instead).
- `(conv_id, ts)` for transcripts, `(outcome, ts)` for filtering, `documents.uploaded_at`.
- Indexes are created at start-up (`ensure_indexes`), which also proves the connection works. Changing `CHAT_LOG_RETENTION_DAYS` later updates the TTL index in place (`collMod`), and switching between `0` and a number replaces the index; it does not block start-up.

### What a conversation is

A conversation id is kept in Redis (`conv:<session id>`, same lifetime as the chat history, 30 minutes). A new id starts after "New chat" or after 30 minutes without messages, so one browser tab can produce several conversations.

### How data is written

After the reply is sent, a background task writes the turn. If MongoDB is down the failure is logged and **the visitor never notices**. The cost is that those turns are lost from analytics.

- No `MONGO_URI`: the chat log would stay in memory (last 5000 turns), but the knowledge base needs Atlas, so the assistant is not ready and answers `503`. Only the tests run without it.
- `MONGO_URI` set but unreachable: in development it falls back to memory with a warning; in production the app refuses to start.
- Documents left `queued`/`processing` by a restart are marked `failed` at start-up. This assumes one worker process (the default): with several workers a late-starting worker could mark another worker's in-flight upload as failed.

### What is never stored

Raw session ids, IP addresses, uploaded screenshots, audio, API keys. Masking catches emails and long digit sequences only; **names and addresses typed in sentences are not detected**, so treat the chat log as personal data (retention, access control, privacy notice).

### Handy queries (mongosh)

```js
// questions with no answer, last 30 days, most frequent first
db.turns.aggregate([
  { $match: { outcome: "no_info", ts: { $gte: new Date(Date.now() - 30*864e5) } } },
  { $group: { _id: "$question_key", n: { $sum: 1 }, example: { $last: "$question" } } },
  { $sort: { n: -1 } }, { $limit: 20 }
])

// share of unanswered per day
db.turns.aggregate([
  { $match: { outcome: { $in: ["answered", "web_answered", "no_info"] } } },
  { $group: { _id: { $dateToString: { format: "%Y-%m-%d", date: "$ts" } },
              total: { $sum: 1 },
              missed: { $sum: { $cond: [{ $eq: ["$outcome", "no_info"] }, 1, 0] } } } },
  { $sort: { _id: 1 } }
])

// slowest answers
db.turns.find({ cached: false }).sort({ latency_ms: -1 }).limit(10)
```

## 1. Atlas Vector Search: the knowledge base

The knowledge base is an ordinary collection (`ATLAS_VECTOR_COLLECTION`, default `kb_chunks_v2`) in the same Atlas database as the chat log. Each chunk is one document holding its text, metadata and embedding. A **vector search index** (`ATLAS_VECTOR_INDEX`, default `kb_vector_index`) over the `embedding` field lets `$vectorSearch` find the closest chunks.

- Similarity: cosine. Dimension: `EMBED_DIM` (1536 for OpenAI `text-embedding-3-small`). At start-up the app checks the existing index and refuses to run on a dimension mismatch.
- The index is created automatically when `ATLAS_CREATE_INDEX=true`. **It takes about a minute to build**; until then searches return nothing and the bot answers "no information". Check the index status (Active) in the Atlas UI.
- `$vectorSearch` exists **only on Atlas**. A local or Docker MongoDB cannot run it, which is why there is no Mongo container.
- The database user needs permission to create search indexes (or create the index in the Atlas UI and set `ATLAS_CREATE_INDEX=false`).
- Embeddings are computed by the embedding provider (`EMBED_PROVIDER`: OpenAI by default, or a local model), not by Atlas. The old MiniLM vectors stay in `kb_chunks` until you delete that collection.

### Document shape

```
_id        web-3fa91c0b22de-0007        <kind>-<12-hex sha1 of page key>-<chunk index, 4 digits>
embedding  [EMBED_DIM floats]                 embedding of  "<title>\n<chunk text>"
...metadata fields, see below
```

Website chunk:

```json
{ "_id": "web-3fa91c0b22de-0007", "source": "website", "url": "https://thehelloq.com/help/privacy",
  "title": "Privacy", "chunk": 3, "text": "…the chunk text…", "embedding": [0.01, "…"] }
```

PDF chunk:

```json
{ "_id": "doc-…-0002", "source": "document", "file": "guide.pdf", "title": "HelloQ User Guide",
  "page": 12, "chunk": 2, "text": "…", "embedding": ["…"] }
```

| Field | Used for |
|---|---|
| `text` | Shown to the model as context. **Required.** |
| `source` | `website` or `document`. If missing (legacy records) it is inferred: has `page`/`file` → document, has `url` → website |
| `url`, `title`, `page`, `file` | Source links shown to the user |
| `chunk` | Position within the page (debugging) |
| `embedding` | The vector. Removed from search results before they leave the adapter |

### Score scale

For cosine similarity Atlas returns `(1 + cosine) / 2`, so unrelated text scores about 0.5. The thresholds in this app (`MIN_EVIDENCE_SCORE` 0.42, `MIN_CONTEXT_SCORE` 0.30) are written for the raw cosine value, so the adapter converts back with `cosine = 2 × score − 1` (never below 0). This conversion is from Atlas's documentation and was **not verified against a live cluster**: run `python -m scripts.eval_retrieval` after your first ingestion and check that good questions score well above the thresholds and nonsense scores near 0.

### Why IDs are stable

The prefix depends only on *which page or file* it is, and the suffix on chunk position. Re-ingesting the same page replaces its documents in place (`ReplaceOne` with upsert). If the page got shorter, `delete_stale()` removes leftover chunks whose `_id` starts with the prefix but is not in the new set. New chunks are written **before** old ones are deleted, so a failed run never leaves a page empty.

### Deleting a page's content

Documents uploaded in the dashboard are removed with the Delete button. For website pages, delete the matching documents in Atlas (filter on `url`, or on the `_id` prefix). Removing a page from the website does **not** remove it from the knowledge base automatically.

### Moving from Pinecone

Nothing is migrated. Run `scripts.ingest_website` again and upload your PDFs again. Changing the embedding model later needs a new collection and index name, then re-ingest.

## 2. Key-value store (Redis or memory)

All access goes through the `KeyValueStore` interface (`get`, `set`, `incr`, `delete`, each with a TTL), with three implementations:

| Class | When used |
|---|---|
| `RedisKV` | `REDIS_URL` set. Keys are prefixed with `REDIS_PREFIX` (default `helloq:`) |
| `MemoryKV` | No `REDIS_URL`. Per-process, capped at 50,000 keys, lost on restart. **Dev only**: with several workers each has its own counters |
| `ResilientKV` | Wraps Redis. On a connection error it switches to memory for 30 s, then retries Redis, so a Redis outage degrades limits instead of taking the chat down |

### Keys

| Key pattern | Value | TTL | Purpose |
|---|---|---|---|
| `rl:<rule>:<subject>:<window>` | integer counter | window + 5 s | Fixed-window rate limit. `rule` is e.g. `chat-session-min`; `subject` is session id or IP |
| `budget:llm:<YYYY-MM-DD>` | integer counter | 2 days | Daily LLM call cap (`DAILY_LLM_MESSAGE_CAP`; `0` = unlimited) |
| `history:<session id>` | JSON list of `{role, content}` | `HISTORY_TTL_SECONDS` (30 min), refreshed on write | Server-side conversation memory |
| `cache:version` | unix time | ~10 years | Bumped on re-ingest to invalidate the cache |
| `cache:answer:<version>:<sha256-prefix>` | JSON `{answer, sources, recommended_video}` | `ANSWER_CACHE_TTL_SECONDS` (1 h) | Exact-match cache for first-turn questions |

Details:
- **History** is trimmed to `HISTORY_MAX_MESSAGES` (12) and each message truncated; malformed JSON or unexpected roles are ignored, never crash.
- **Cache key** is the lower-cased, whitespace-collapsed question. Only `answered` outcomes are cached, never blocked, no-info or budget answers. `ANSWER_CACHE_TTL_SECONDS=0` disables it.
- **Redis `incr`** uses a pipeline and sets the expiry only on first creation (or if a key lost its expiry), so a window is not extended by traffic.
- **Counter semantics:** fixed windows, so a burst of up to 2× the limit is possible across a boundary.

### Privacy

History holds the visitor's messages for up to 30 minutes. Logs store only a short hash of the session id; the question text is logged only when `LOG_QUESTIONS=true`. Do not enable that without a retention and privacy decision.

## 3. Files

| Path | Content |
|---|---|
| `app/content/videos.json` | Tutorial catalogue: `id`, `title`, `url`, `description`, `keywords` |
| `evals/golden.example.json` | Template for retrieval evaluation cases |
| `data/` | Place PDFs here. Gitignored; see `data/README.md` |

`videos.json` entry:

```json
{ "id": "profile_settings", "title": "…", "url": "https://youtu.be/3qPbNs_jVpA",
  "description": "…", "keywords": ["privacy", "online status"] }
```

URLs must be HTTPS YouTube links with an 11-character id, otherwise the entry is skipped (`youtube_id()`).

## 4. Backup and recovery

- The knowledge base (`kb_chunks_v2`) is rebuildable: re-run the ingestion scripts (PDFs uploaded in the dashboard must be uploaded again), or re-embed an older collection with `python -m scripts.reembed_kb --from kb_chunks`. The **chat history is the part you cannot rebuild**, so turn on Atlas backups. Both live in the same Atlas cluster. The source of truth for the knowledge base is your website and documents.
- Redis holds nothing you cannot lose. If it is wiped, visitors lose conversation context and counters reset.
- Nothing else needs backing up besides `.env` (keep secrets in a secret manager).

## 5. Growing later

Natural next additions to MongoDB: visitor feedback (thumbs up/down on a turn), a `reviewed` flag on unanswered questions, per-admin accounts with an audit log, and CSV export. All fit the current repository interface.
