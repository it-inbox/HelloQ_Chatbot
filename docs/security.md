# Security

The chatbot is public: anyone on the internet can send it text, images and audio, and every message can cost money. This document lists what was considered and what protects against it.

## Threats and defences

| Threat | Defence | Code |
|---|---|---|
| Stealing a shared API key from page source | No secret in the browser. Visitors get a short-lived signed token (HMAC-SHA256, constant-time compare). `API_TOKEN` is for servers only | `infra/security.py`, `api/deps.py` |
| Bots draining your LLM budget | Per-session and per-IP limits, session-creation limit per IP, hard daily cap on LLM calls | `infra/rate_limit.py` |
| Prompt injection ("ignore previous instructions…") | Input pattern blocklist after Unicode normalisation; untrusted data framing in the prompt; tag characters defanged; model told never to follow instructions inside data | `guardrails/input.py`, `agent/prompts.py` |
| Injection hidden in a screenshot | Image description is checked with the same patterns and dropped if suspicious | `agent/nodes.py` |
| Data exfiltration via model output (hostile image or link URL) | Images stripped; only allow-listed HTTPS links survive | `guardrails/output.py` |
| XSS through answers | Frontend builds DOM nodes from a parsed tree. No `innerHTML`. Only `http(s)`/`mailto` links. Strict CSP (`script-src 'self'`) | `web/static/js/markdown.js`, `frontend/chat/src/markdown.js`, `main.py` |
| Malicious file uploads | Magic-byte check; size cap; allowed types only; 8 MB request cap | `services/images.py`, `main.py` |
| Cross-site abuse | CORS allow-list; GET/POST only | `main.py` |
| Clickjacking | CSP `frame-ancestors` limited to `EMBED_ALLOWED_ORIGINS` | `main.py` |
| Wrong or invented answers | Evidence gate; model restricted to retrieved context; no sources shown when there was no evidence | `agent/routing.py` |
| Session forgery / history tampering | History is stored server-side keyed by signed session id | `infra/history.py` |
| Dashboard takeover | Salted hash, separate admin token key, login rate limit, expiring token, optional network restriction | `admin/auth.py`, `api/admin.py` |
| Personal data in analytics | Masking before storage, retention TTL, no IPs | `storage/privacy.py`, `storage/mongo.py` |
| Starting insecurely by accident | In production the app refuses to start on a short secret, wildcard origins or missing keys | `config.py`, `container.py` |
| Secrets in logs | Questions not logged by default; session ids logged as a short hash | `api/chat.py` |
| Redis outage | `ResilientKV` falls back to memory instead of failing | `infra/kv.py` |

## Session tokens

Format: `v1.<session id>.<expiry unix time>.<signature>`.
- Signed with `SESSION_SECRET` (≥ 32 characters enforced in production).
- Expire after `SESSION_TTL_SECONDS` (12 h).
- Rotating the secret invalidates all sessions at once (visitors silently get new ones).
- A token proves "this browser got a token from us", not who the person is. It stops casual abuse, not a determined script that requests many sessions (that is why session creation is also limited per IP).

## Admin dashboard

- **Sign-in:** one account from `ADMIN_USERNAME` and `ADMIN_PASSWORD_HASH` (salted PBKDF2-SHA256, 310,000 rounds; the password itself is never stored). Create the hash with `python -m scripts.hash_password`; use at least 12 characters.
- **Token:** `a1.<expiry>.<signature>`, HMAC with a key derived separately from `SESSION_SECRET`, valid 8 hours. A visitor token cannot be used as an admin token or the other way round (tested).
- **Brute force:** 5 login attempts per minute per IP, failures logged with a hashed IP, and the password check always runs so response time does not reveal whether the username exists. A very determined attacker with many IPs could still guess; use a long password and, ideally, put the dashboard behind a VPN or IP allow-list.
- **Uploads:** content must start with `%PDF-`, file names are sanitised, size capped by `MAX_UPLOAD_MB`, a temporary copy is always deleted, PDFs over 500 pages rejected. Weaknesses: the server reads the multipart body before it checks the token, so an unauthenticated client can make it buffer up to about `MAX_UPLOAD_MB`. Limit this at the reverse proxy for `/api/admin/documents` (for example allow only your office IPs).
- **Errors:** internal error details are never returned; a failed PDF shows a short generic message.
- **Test chat:** it is a normal visitor, so it has no extra power.

## Chat log (MongoDB)

- Emails and long digit sequences (phones, cards) are masked **before** saving; names and addresses written in sentences are not. Treat the log as personal data.
- Chats are deleted automatically after `CHAT_LOG_RETENTION_DAYS` (default 90).
- Visitors' IP addresses and raw session ids are not stored.
- Anyone with the admin password or database access can read conversations. Restrict both, and tell users in your privacy notice that chats are stored for service improvement.
- Field names in MongoDB updates come only from a fixed list of outcomes, so message content can never become a query or field operator.
- MongoDB is on Atlas, not in Docker. Give the database user only the access it needs, keep the Network Access list to your server IPs, and never commit `MONGO_URI`.

## Headers set on responses

`Content-Security-Policy`, `X-Content-Type-Options: nosniff`, `Strict-Transport-Security` (production only). The CSP allows scripts and styles only from the same origin and images from the same origin, `data:`/`blob:` (for the screenshot preview) and `img.youtube.com` (video thumbnails).

## What remains your responsibility

1. **Put it behind HTTPS** and a proxy you control. IP limits are only meaningful if `X-Forwarded-For` is set by *your* proxy.
2. **Keep secrets out of git.** `.env` is gitignored; use your platform's secret store in production.
3. **Use Redis** when running more than one process, or rate limits are per-process and easy to bypass.
4. **Consider CAPTCHA** (for example Cloudflare Turnstile) on session creation if you see scripted abuse.
5. **Privacy policy.** Messages are sent to Groq (and Tavily if enabled) and embedded locally. Tell users, and check your obligations before enabling `LOG_QUESTIONS`.
6. **Content rights.** Only index content you are allowed to use. The crawler obeys `robots.txt` but that is not a licence.
7. **Dependency updates.** Requirements are not pinned. Generate a lockfile and run `pip-audit` or Dependabot.
8. **Medical, legal and safety content.** The prompt declines these and handles danger by pointing to emergency help, but a dating app can attract sensitive conversations. Review real transcripts (with consent and retention rules) before launch.

## Known limits

- Regex-based injection detection is a speed bump, not a guarantee. The layered design (data framing + output filtering + no secrets reachable by the model) is what limits damage.
- Fixed-window rate limits allow short bursts at window edges.
- The daily cap is global: an attacker who exhausts it blocks real users. Per-IP limits slow this down but do not prevent it.
- No authentication of real users, so history is per browser session only.
- The request-size limit in the backend relies on the `Content-Length` header. In Docker Compose nginx enforces a real limit (`client_max_body_size 25m`) on the dashboard port; **do not expose the backend port directly to the internet** without a proxy that does the same.
- The admin login is a single shared account with no per-person audit trail.

## Incident quick actions

| Situation | Do this |
|---|---|
| Cost spike | Lower `DAILY_LLM_MESSAGE_CAP` (restart) or set `GROQ_API_KEY` to blank to force 503s |
| Suspected token abuse | Rotate `SESSION_SECRET` |
| Bad content in answers | Remove the page's chunks from Atlas, re-ingest, bump cache version (scripts do this) |
| Leaked key | Rotate it at the provider, update `.env`, restart |
