# Request flow

This document follows one visitor from page load to answer. Names in `code font` are real files or functions.

## 1. Page load and session

```mermaid
sequenceDiagram
    participant B as Browser (app/web)
    participant A as FastAPI
    participant K as KV store (Redis or memory)
    B->>A: GET /
    A-->>B: index.html (+ CSP, nosniff headers)
    B->>A: POST /api/session
    A->>K: rate limit: session creates per IP
    A-->>B: {token, expires_in}
    Note over B: token kept in memory,<br/>sent as X-Session-Token
```

The token is `v1.<session id>.<expiry>.<HMAC signature>`. The server needs no database to verify it: it recomputes the signature with `SESSION_SECRET`. If the token expires, the widget asks for a new one.

## 2. Sending a message

```mermaid
flowchart TD
    A[POST /api/chat] --> B{valid token?}
    B -- no --> X1[401]
    B -- yes --> C{providers ready?}
    C -- no --> X2[503]
    C -- yes --> D[rate limits: session/min, IP/min, IP/day]
    D -- exceeded --> X3[429 + Retry-After]
    D --> E[load history for this session]
    E --> F{image attached?}
    F -- yes --> G[validate bytes, spend 1 budget unit, vision model describes it]
    F -- no --> H
    G --> H{first turn, text only?}
    H -- yes --> I{answer cache hit?}
    I -- yes --> R1[return cached answer]
    I -- no --> J
    H -- no --> J[run the LangGraph pipeline]
    J --> K[build sources list]
    K --> L[save exchange to history unless blocked]
    L --> M[cache answer if outcome = answered and cacheable]
    M --> R2[return answer, sources, video]
```

Order matters: the cheap checks (token, rate limit, size) run before anything that costs money (vision model, embeddings, LLM).

## 3. Inside the pipeline

Detailed in [aipipeline.md](aipipeline.md). In short:

```
check_input → blocked or small talk? → return canned reply (no embedding, no LLM)
            → retrieve (embed + Atlas Vector Search)
                 → strong match      → generate → recommend → done
                 → weak, web enabled → web_search → generate or fallback → recommend
                 → weak, web off     → fallback ("I couldn't find that") → recommend
```

## 4. What the browser does with the reply

`app/web/static/js/main.js` receives `{answer, sources, recommended_video, cached}`.

- `markdown.js` parses the answer into a tree of nodes.
- `ui.js` builds DOM elements from that tree. It never uses `innerHTML`, never loads remote images, and only makes `http(s)` and `mailto` links.
- Sources and the video card are rendered separately and validated again (HTTPS only, 11-character YouTube id).

## 5. Voice

```
mic → MediaRecorder → POST /api/transcribe (multipart file) → text appears in the input box
reply → "listen" button → POST /api/speak {text} → WAV audio plays
```

`/api/speak` strips Markdown and URLs, splits the text into pieces of at most 200 characters (the TTS limit), synthesises up to 5 pieces, and joins the WAV files.

## 6. New chat

`POST /api/chat/reset` deletes the server-side history for the session. The next message starts fresh and can use the answer cache again.

## 7. Logging for analysis

After the reply is sent, a background task writes the exchange to MongoDB (masked, see [db.md](db.md#0-mongodb-chat-log-and-documents)). Cached replies are logged too (`cached: true`); blocked messages are logged (outcome `blocked`) but not added to the conversation history. A write failure is logged and never reaches the visitor. The dashboard reads this data; see [dashboard.md](dashboard.md).

## Outcomes

Every pipeline run ends with one `outcome`, written to the log line.

| outcome | Meaning | Cached? | Saved to history? |
|---|---|---|---|
| `answered` | Answered from the knowledge base | yes (first turn) | yes |
| `web_answered` | Answered from web search | no | yes |
| `contextual_answered` | Follow-up ("explain more") or screenshot question answered from the conversation / screenshot when the knowledge base had no strong match | no | no |
| `no_info` | Nothing relevant found, the model had no answer, or the answer was not grounded | no | yes |
| `off_topic` | Out of scope (code, other software, general knowledge, internal details, screenshot of another app) | no | yes |
| `sensitive` | Self-harm, abuse or blackmail, hacked account, billing incident: fixed reply, shown in the dashboard's unanswered list | no | yes |
| `smalltalk` | Greeting, thanks, bye, "help" | no | yes |
| `blocked` | Input rejected by guardrails | no | **no** |
| `budget` | Daily LLM cap reached | no | yes |
| `error` | Model returned empty text | no | yes |

If the pipeline raises an exception the API returns `502` and nothing is saved.
