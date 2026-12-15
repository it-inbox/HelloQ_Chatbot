# Embeddings (OpenAI `text-embedding-3-small`)

The knowledge base, the search for every question and the video matching all use one embedding model.
The default is OpenAI `text-embedding-3-small`; a local model is still available.

| Setting | Default | Meaning |
|---|---|---|
| `EMBED_PROVIDER` | `openai` | `openai` or `local` |
| `EMBED_MODEL` | `text-embedding-3-small` | for `local`: `sentence-transformers/all-MiniLM-L6-v2` |
| `EMBED_DIM` | `1536` | must match the model (`local` MiniLM = 384) |
| `OPENAI_API_KEY` | (empty) | environment or secret manager only, never in a committed file |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | any OpenAI-compatible `/embeddings` endpoint |
| `EMBED_TIMEOUT_SECONDS` | `15` | per request |
| `ATLAS_VECTOR_COLLECTION` / `ATLAS_VECTOR_INDEX` | `kb_chunks_v2` / `kb_vector_index_v2` | a new pair, because the vector size changed |

## What happens on each message
1. The question is embedded once for knowledge-base search (a small in-memory cache returns repeated questions without a call).
2. After an answer, the question and the answer are embedded together in **one** call for the video check.

So an answered message makes up to two OpenAI calls (about 100 to 300 ms each; measure on your server). Passwords, OTPs, card numbers and phone numbers are masked before either call.

## If OpenAI is unreachable
The OpenAI embedder retries 429 and 5xx errors and timeouts (up to 3 tries, with waits). If it still fails:
- the knowledge base cannot be searched, so the visitor gets "I'm having trouble searching right now…" and the outcome `error` (the web-search fallback is used if it is on);
- the video check is skipped;
- the start-up check (`warm_up`) fails loudly if the key, model or `EMBED_DIM` is wrong.

Error messages contain only the HTTP status and OpenAI's error code, never the key.

## Migrating from MiniLM (one time)
Vectors from different models cannot be mixed, so the new model gets a **new collection and index**. Your PDFs and website pages do not need to be uploaded again.

1. Set `OPENAI_API_KEY` in your environment. Keep `.env` `ATLAS_VECTOR_COLLECTION=kb_chunks_v2`, `ATLAS_VECTOR_INDEX=kb_vector_index_v2`, `EMBED_DIM=1536`.
2. Run `python -m scripts.reembed_kb --from kb_chunks`. It reads every chunk's text from the old collection, embeds it with the new model and writes it to the new one. The old collection is not changed.
3. Wait about a minute for the new Atlas vector index to build, then start the app.
4. **Re-check the thresholds.** `MIN_EVIDENCE_SCORE`, `MIN_CONTEXT_SCORE` and the three `VIDEO_*` scores were chosen for MiniLM; cosine scores from OpenAI vectors are distributed differently. Run your test questions (see `docs/guardrails.md`) and adjust them using the `video best=... score=...` log lines and the match scores in the dashboard.
5. To go back: set the three old values (`EMBED_PROVIDER=local`, `EMBED_MODEL`, `EMBED_DIM=384`, collection and index names) and restart.

## Privacy
With `EMBED_PROVIDER=openai`, visitors' (already masked) questions and your knowledge-base text are sent to OpenAI to be embedded. Mention this in your privacy notice and check OpenAI's current data-use terms for the API.

## Docker
The image no longer contains PyTorch or a model by default. For `local` embeddings build with
`--build-arg EMBED_PROVIDER=local` (and `--build-arg EMBED_MODEL=...` if different).
