# Admin dashboard

A single React page (`frontend/dashboard/`) for the people who run the chatbot. It reads data from the backend's `/api/admin/*` endpoints and embeds the real chatbot for testing. That chat is the shared `frontend/chat/` package (`@helloq/chat`), the same code your React website uses, so the two always look and behave alike ([widget.md](widget.md)).

> **Status:** written and syntax/import-checked, but never built or opened in a browser (package downloads were blocked where it was created). Expect to fix small things on the first `npm run dev`.

## Page layout

```
┌──────────────────────────────────────────────────────────────┐
│ Logo  HelloQ Support Dashboard   [7/30/90 days] Refresh  Out │
├──────────────────────────────────────────────────────────────┤
│ Key numbers (6 cards)                                        │
│ Messages per day (chart)                                     │
│ Questions the bot could not answer      [Show 5|10|20] < >   │
│ Conversations (search, filter, transcript) [Show 5|10|20] <> │
│ Knowledge base (upload, search, filter)    [Show 5|10|20] <> │
│                                                          (💬)│
└──────────────────────────────────────────────────────────────┘
```

The chat is a small round button in the bottom-right corner (the same button your website shows). Click it to open the chat and test the bot; click it again, the **×**, or press Esc to close. The conversation is kept while the page is open.

## Tables: how many rows to show

The three tables (unanswered questions, conversations, knowledge base) show the **newest 5 rows** by default. Under each table, **Show 5 / 10 / 20 rows** changes the page size, and **Previous / Next** move between pages ("6–10 of 23"). Changing the size, a filter or a search goes back to page 1. If you remove the last row of a page the table steps back one page.

## Sections

| Section | Shows | Source endpoint |
|---|---|---|
| Key numbers | Messages, conversations, answer rate, average response time (cached replies excluded), cache rate, AI calls today vs. cap | `GET /api/admin/stats?days=` |
| Messages per day | Stacked bars: handled vs. not answered, one bar per UTC day | same |
| Unanswered questions | Identical questions grouped, most asked first, with the closest-match score. Paged | `GET /api/admin/unanswered?skip=&limit=` |
| Conversations | Paged list, search over all questions, filter by result, full transcript with sources, score, latency | `GET /api/admin/conversations[/{id}]` |
| Knowledge base | **Everything the bot knows**, one row per website page or PDF: source type, title and address, status, pages, chunks, when it was added. Search, filter by source, paged. Upload and remove from here | `GET /api/admin/knowledge`, `POST/DELETE /api/admin/documents`, `DELETE /api/admin/knowledge/sources/{prefix}` |
| Test chat | The round button: text and screenshot questions, sources, video suggestion, "New chat" | `/api/session`, `/api/chat`, `/api/chat/reset` (visitor API) |

Numbers refresh every 60 s and with the Refresh button. Dates and days are **UTC**.

### How to read "Answer rate"

`answered ÷ (answered + not answered)`. Greetings, blocked messages and budget limits are left out, so it measures only real questions. Below 70 % the card turns amber.

### Using "Questions the bot could not answer"

Each row is a question that found no good match. The closest-match score tells you why: below about 0.30 means you have no content on the topic (write or upload it); between 0.30 and 0.42 means related content exists but is too weak (improve the page or tune `MIN_EVIDENCE_SCORE`). After adding content, ask the question in the test chat.

## Sign-in

- One admin account from the environment: `ADMIN_USERNAME` and `ADMIN_PASSWORD_HASH`.
- The token is kept in `sessionStorage` (cleared when the tab closes) and expires after `ADMIN_TOKEN_TTL_SECONDS` (8 h). When the server answers 401 the page returns to the sign-in form.
- Login attempts are limited to 5 per minute per IP.
- If `ADMIN_PASSWORD_HASH` is empty the API answers 503 and nobody can sign in.

## The test chat is a real visitor

It requests a normal visitor session and calls the same `/api/chat` as your website. So it uses real credits, obeys the same rate limits, goes through the answer cache (the "answered from cache" note), and **its conversations are logged** like any other. It never receives admin rights.

## Knowledge base table

Rows come from two places and are merged (`app/admin/knowledge.py`):

| Source label | What it is | Can be removed here |
|---|---|---|
| Uploaded PDF | A PDF uploaded in this dashboard. Has a status (Waiting / Processing / Ready / Failed) | Yes |
| Website page | A page indexed by `scripts.ingest_website`; one row per web address | Yes, removes that page's chunks |
| PDF file | A PDF added with `scripts.ingest_pdf` | Yes, removes that file's chunks |

- **Chunks** is how many pieces of text the bot can search for that row. **Pages** is only known for PDFs.
- **Added** is when it was last indexed. Content indexed before this feature existed shows "–" and is listed last; it cannot be removed here (remove it in Atlas) until you ingest it again, which stamps it.
- The list is read from Atlas on every load by counting chunks per source, which is fine for knowledge bases up to tens of thousands of chunks.
- Removing a page deletes its chunks and clears the answer cache. Re-running the crawler brings it back if the page still exists on your website.

## Document upload

1. Pick a PDF (and an optional title) and press Upload. The browser checks type and size first.
2. The server verifies the bytes start with `%PDF-`, sanitises the file name, stores a temporary copy and answers `202 Accepted`.
3. A background job reads the pages, chunks, embeds and writes to Atlas, then updates the status. The temporary file is always deleted.
4. Scanned PDFs (images only) fail with a clear message. More than 500 pages fails too.
5. Delete removes the vectors first, then the record, then clears the answer cache. A document still processing cannot be deleted.
6. If the server restarts mid-processing the document is marked Failed ("Interrupted by a server restart") so it never hangs.

## Local development

```bash
# terminal 1
cd backend && uvicorn app.main:app --reload
# terminal 2
cd frontend/dashboard && npm install && npm run dev      # http://localhost:5173
```

Vite forwards `/api`, `/health` and `/ready` to `http://localhost:8000` (change with `BACKEND_URL`). The browser therefore sees one origin and no CORS configuration is needed.

## Production

`frontend/dashboard/Dockerfile` builds the app and serves it with nginx on port 8080. nginx forwards `/api/` to the backend and sets strict security headers (no inline scripts or styles, no framing). The React code uses no inline `style` attributes so this policy works.

Put it behind HTTPS, and ideally restrict the dashboard to your office network or a VPN as well: the password is the only protection.

## Code map

```
frontend/dashboard/src/   (the transcript view also uses Markdown from @helloq/chat)
  App.jsx                 sign-in switch, header, page layout, 60 s refresh
  components/
    Login.jsx             sign-in form
    KpiCards.jsx          the six numbers
    DailyChart.jsx        SVG bar chart (no chart library)
    Unanswered.jsx        paged table
    Conversations.jsx     paged list, search, filter
    TranscriptModal.jsx   transcript dialog (Escape closes, focus restored)
    Documents.jsx         knowledge base: upload form, merged source table, search, filter, polling
    Pager.jsx             "Show 5/10/20" + Previous/Next, shared by the three tables
  lib/
    api.js                admin API calls, token handling (the visitor chat API lives in @helloq/chat)
    format.js             number/date/label helpers (tested)
    paging.js             page sizes and range wording (tested)
    useAsync.js           small data-loading hook
  styles.css              light and dark theme, responsive layout
```

Dependencies are deliberately minimal: React, React DOM, Vite and its React plugin. No UI kit, router, state library or chart library.

## Known limitations

- One shared admin login, no roles or audit trail of who deleted what.
- No export (CSV) of chats yet, no per-day drill-down, no feedback buttons (thumbs up/down) from visitors.
- Charts show UTC days, not your local time zone.
