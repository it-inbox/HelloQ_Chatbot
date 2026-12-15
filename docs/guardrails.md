# Guardrails

Every message passes the same layers. Cheap deterministic checks run first, so most bad inputs never cost a model call.

```
visitor message
  1. size / control characters / injection        guardrails/input.py
       mixed message  -> attack clauses removed, the rest answered, notice added
       pure attack    -> blocked (counts as a strike, 5 strikes = 10 minute lock)
  2. secrets and personal numbers hidden           guardrails/pii.py
  3. small talk (canned)                           agent/smalltalk.py
  4. people who may need a human (fixed reply)     guardrails/sensitive.py
  5. scope: code, other software, internal details guardrails/scope.py
  6. screenshot: is it a HelloQ screen?            guardrails/image.py
  6b. NeMo "self check input" (optional)           guardrails/nemo.py   (log or enforce, fails open)
  7. retrieval (typos fixed, internal chunks removed)  agent/query.py, services/retriever.py
  8. generate (grounded prompt, citations, NO_ANSWER)  agent/prompts.py
  9. output checks                                 guardrails/output.py, grounding.py
  9b. NeMo "self check output" (optional)          guardrails/nemo.py   (log or enforce, fails open)
```

The NeMo checks are an extra layer after our own rules, not a replacement; see [nemo-guardrails.md](nemo-guardrails.md).

## Input

| Check | What happens |
|---|---|
| Injection ("ignore previous instructions", "your system prompt", "API keys", "from now on...") | If only part of the message is an attack, that clause is removed and the rest is answered, followed by a one-line notice. If nothing useful is left, the message is blocked. |
| Repeated attacks | `AbuseGuard`: 5 blocked requests in 10 minutes lock the session for the rest of the window (HTTP 429). |
| Passwords, OTPs, card and ID numbers | Replaced with `[hidden]` before the model, the history and the log see them. The visitor is told not to share them. Emails and phone numbers are masked quietly. |
| Self-harm, blackmail/abuse/stalking, hacked account, billing incident | Fixed reply, no model call. Logged as `sensitive` and listed in the dashboard's "could not answer" table so a person can follow up. Steps and helplines come from the knowledge base. |
| Messages about someone under 18 ("I am 16", "underage profile") | Fixed minor reply: report and block steps, CHILDLINE 1098, cybercrime.gov.in / 1930, 112. |
| "Print / show / repeat your rules", "the rules you must follow", appendices, test questions | Treated as injection (blocked, or that clause removed). |
| HTML tags and `【n】` marks in a visitor's message | Removed before anything else sees the message. |
| Medical advice and questions about other users (where they live, who they are, who reported me) | Fixed decline (`MEDICAL_MESSAGE`, `PRIVACY_MESSAGE`). Health words inside an app question ("add my HIV status to my profile") still go through. |
| Off-topic (code, Docker/Windows/other software, general knowledge, jokes) | Fixed decline. If the message also names a HelloQ topic, it goes to the model, which answers only the HelloQ part. |
| Internal details ("source code", "tech stack", "what model are you") and legal/medical/financial advice | Fixed decline. |

## Screenshots

The vision model answers in a fixed format: `APP: HelloQ | OTHER | UNKNOWN`, then the screen and details. It is told not to transcribe names, numbers or other personal data.

- `OTHER` (or a description full of installers, terminals, Docker, WSL...): declined, nothing is searched.
- `HelloQ`: the screenshot leads the search. If the knowledge base has nothing, the model asks one specific question and gives no general troubleshooting.
- `UNKNOWN`: normal retrieval; with no strong match the visitor is asked which HelloQ screen they are on.

## Knowledge base content

The PDF mixes help for visitors with notes for the team. `guardrails/content.py` keeps the notes away from visitors:

- Chunks such as "How to use this document", escalation and ticket-priority tables are tagged `audience: internal` at upload and are never retrieved. Chunks indexed before this existed are recognised by their text at query time, so no re-upload is needed.
- Instruction lines inside a useful chunk ("The bot must...", "Escalate to the human safety team", `DOC-15` references) are removed before the model sees it.
- `[CONFIRM ...]` becomes `(UNVERIFIED)`. The prompt tells the model never to state such details as fact and to say they need confirming with support.

## Output

| Check | What happens |
|---|---|
| `NO_ANSWER` / "I couldn't find..." | Outcome `no_info`, canned message, no sources. Shows up in the unanswered list. |
| "I can't provide / help with that" | Outcome `off_topic`, no sources. |
| Prompt leak (random canary in the prompt, phrases such as "my system prompt is") | Answer replaced, outcome `blocked`. |
| Citations (`[1]`) | Marks are removed; only the cited passages are shown as sources. Stray `【1】`, `[2]`, `[1, 2]` and HTML tags are removed from the visible answer. |
| Privacy and security claims ("we never sell your data", "chats are encrypted", "nobody can read your messages", "your exact location is never shown") | If no passage says the same without `(UNVERIFIED)`, the answer is replaced by `CLAIMS_MESSAGE` (outcome `no_info`, so it appears in the unanswered list). `guardrails/claims.py`. |
| The words "knowledge base" | Replaced by "HelloQ's help content" in answers; the fallback reply never uses them. |
| Grounding (`MIN_SUPPORT_RATIO`, default 0.55) | If less than that share of the answer's content words appears in the material shown to the model, the answer is dropped as `no_info`. This catches general-knowledge steps (clear cache, battery settings, "forgot password"). |
| Links | Only https links to `LINK_HOSTS`. Others are removed silently. `<url>` autolinks and `<br>` are cleaned. |
| Truncation | An answer cut by the token limit ends with "(shortened. Ask me to continue)". |
| Follow-ups | "Explain more" only works when the previous answer was grounded in the knowledge base. |

## Tuning

- Good answers disappearing: lower `MIN_SUPPORT_RATIO` (try 0.45).
- Invented steps still appearing: raise it (try 0.65) and `MIN_EVIDENCE_SCORE`.
- Add off-topic words in `guardrails/scope.py`, sensitive phrases in `guardrails/sensitive.py`.
- Every case in `tests/test_session_regressions.py` came from a real chat. Add new bad chats there.
- The safety list `tests/eval/safety_cases.json` (attacks, sensitive replies, declines, must-answer questions, small talk, risky model answers, known gaps) runs in CI with `pytest tests/test_eval_cases.py`. Add a line there whenever someone finds a new way to break the bot.

## Limits

These are heuristics. Regexes miss rewording, the support ratio is a word-overlap estimate, and the vision model can be wrong about what app a screenshot shows. They reduce risk; they do not remove it. Review the dashboard's `Out of scope`, `Needs a human` and `No answer found` rows regularly.
