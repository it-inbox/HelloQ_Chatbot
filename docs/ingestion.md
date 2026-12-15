# Ingestion: getting content into the knowledge base

The bot can only answer from what is in the Atlas knowledge base. Ingestion is the process that puts it there. Run it whenever your website or documents change.

```
crawl or read  →  clean  →  chunk  →  embed  →  upsert  →  delete stale  →  bump answer cache
```

## Two ways to add PDFs

1. **Dashboard upload** (no command line): sign in, choose a PDF, press Upload. The server indexes it in the background, and you can watch its status and delete it later. Each upload gets its own id, so the same file name can exist twice. Limits: `MAX_UPLOAD_MB` (20), 500 pages, text PDFs only. See [dashboard.md](dashboard.md#document-upload).
2. **Command line** (`python -m scripts.ingest_pdf`): for bulk or scripted use. These are keyed by file name. They appear in the dashboard's Knowledge base table as "PDF file" and can be removed there. Website pages from `scripts.ingest_website` appear as "Website page", one row per address.

Website pages are always ingested with the command line crawler. Run every command in this document from the `backend/` folder.

## Commands

```bash
# Website (needs Playwright: playwright install chromium)
python -m scripts.ingest_website --dry-run              # crawl + chunk, write nothing
python -m scripts.ingest_website                        # crawl the default site
python -m scripts.ingest_website --url https://thehelloq.com --max-pages 100 --delay 1.0
python -m scripts.ingest_website --allow-host help.thehelloq.com

# PDF (text PDFs only, no OCR)
python -m scripts.ingest_pdf data/user-guide.pdf --title "HelloQ User Guide"

# Retrieval quality check
python -m scripts.eval_retrieval evals/golden.json
```

Always run `--dry-run` first on a new site: read the output to see whether you are indexing real content or just menus.

## Crawler (`app/ingestion/crawler.py`)

1. Reads `robots.txt` (a 404 means allow all) and honours disallow rules.
2. Finds URLs from the sitemap (including sitemap indexes), then follows same-host links.
3. Normalises URLs: strips `#fragments` and query strings, removes trailing slashes, merges `www.` and bare host, skips non-page files (images, PDFs and so on) and other hosts.
4. Opens each page in headless Chromium so JavaScript-rendered content is included, waits for text to appear, and skips pages that stay empty or return HTTP ≥ 400.
5. Removes navigation, header, footer, cookie banners and similar boilerplate, then extracts the title and main text.
6. Waits `--delay` seconds between pages and stops at `--max-pages`.

Only content you have the right to use should be indexed.

## Chunking (`app/ingestion/chunking.py`)

Embedding models work best on passages of a few sentences. `chunk_text()`:
- cleans whitespace but keeps paragraph breaks;
- packs paragraphs, then sentences, into chunks of at most **1000 characters**;
- repeats the last ~**150 characters** at the start of the next chunk (**overlap**) so an answer that straddles a boundary is still found;
- starts overlaps on a word boundary;
- splits an oversized single token by force;
- drops fragments shorter than 80 characters (menus, "Home | About").

Each chunk is embedded as `"<page title>\n<chunk text>"`, which helps short chunks match questions about their topic.

## Indexing (`app/ingestion/pipeline.py`)

- Embeddings are computed in batches of 64 **before** anything is written.
- Chunk IDs are `<kind>-<hash of page URL or file>-<NNNN>` so re-runs update in place (see [db.md](db.md#why-ids-are-stable)).
- After upserting, chunks with the same prefix that are no longer produced are deleted.
- After a successful run, the script bumps the answer-cache version so stale cached answers are not served. This needs the same `REDIS_URL` as the server; without Redis the server's in-memory cache is separate and expires by TTL.

## What a good knowledge base looks like

- One topic per page, with a clear title and plain text.
- Real help-centre or FAQ content beats marketing copy, which matches many questions weakly.
- Put steps in text, not only in images or videos.
- Keep policies and prices on pages that are crawled; the bot is told never to guess them.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| 0 pages found | Site blocks crawlers or needs login; `robots.txt` disallows | Check `robots.txt`; ingest from an exported sitemap or PDF instead |
| Pages found but 0 chunks | Content in images/iframes, or too short | Add text content |
| Answers cite the wrong page | Chunks too generic or overlapping topics | Improve page titles; add to the golden set and tune thresholds |
| Old answer still appears | Answer cache not bumped (different Redis) or TTL not expired | Point scripts at the server's `REDIS_URL`, or wait for `ANSWER_CACHE_TTL_SECONDS` |
| `dimension mismatch` at start | Index built with another embedding model | Use a new index name, or set `EMBED_DIM` to match |
| TLS errors behind a company proxy | Custom root certificate | `USE_SYSTEM_TRUSTSTORE=true` (default) |
| `playwright` error "browser not found" | Chromium not installed | `playwright install chromium` |

## Scheduling re-ingestion

Not built in. A simple option is a weekly cron job or CI schedule that runs `python -m scripts.ingest_website`. Pages deleted from the website are **not** removed from the index automatically (see [db.md](db.md)).

## Evaluating retrieval

`evals/golden.example.json` shows the format:

```json
[ { "question": "How do I hide my online status?", "expect_url_contains": "/privacy" },
  { "question": "Where are read receipts?", "expect_text_contains": "read receipts" } ]
```

`eval_retrieval` reports how often the expected content appears in the top results (recall@k). Run it after changing the chunk size, the embedding model or the thresholds.
