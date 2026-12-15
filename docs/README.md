# Documentation index

Start here, then read in this order if you are new to the project.

| File | Read it to understand |
|---|---|
| [project.md](project.md) | What the product is, who uses it, scope, tech stack, module map |
| [flow.md](flow.md) | What happens, step by step, from a visitor's click to the answer on screen |
| [aipipeline.md](aipipeline.md) | The AI part: LangGraph nodes, retrieval, thresholds, prompts, guardrails |
| [db.md](db.md) | Where data lives: MongoDB Atlas (chat log, documents, vector knowledge base), Redis keys, files |
| [api.md](api.md) | Every HTTP endpoint with request/response shapes and error codes |
| [guardrails.md](guardrails.md) | Every input and output check, screenshot rules, tuning |
| [nemo-guardrails.md](nemo-guardrails.md) | The optional NeMo Guardrails layer: modes, cost, install |
| [embeddings.md](embeddings.md) | OpenAI `text-embedding-3-small`, settings, outage behaviour, migrating from MiniLM |
| [security.md](security.md) | Threats considered, defences, and what is still your responsibility |
| [ingestion.md](ingestion.md) | How website pages and PDFs become searchable chunks |
| [config.md](config.md) | Every environment variable and what to tune first |
| [deployment.md](deployment.md) | Docker, Redis, reverse proxy, scaling, go-live checklist |
| [testing.md](testing.md) | What is tested, how to run it, how to add tests, what is not covered |
| [dashboard.md](dashboard.md) | The React admin page: sections, sign-in, test chat, PDF upload, development and deployment |
| [widget.md](widget.md) | Put the chat on your website as an open/close button (React component or one script tag) |
| [glossary.md](glossary.md) | Plain-language meaning of RAG, embedding, chunk, score and other terms |

The root [README.md](../README.md) is the quick start. Backend paths and commands in these documents are relative to `backend/`; the dashboard is in `frontend/dashboard/` and the shared React chat in `frontend/chat/`.

## Accuracy note

These documents describe the code as written. Several parts were never run in the environment where the project was built: the FastAPI routes, the live calls to Groq, Tavily and LangGraph, the MongoDB code (including Atlas vector search) against a real cluster, and the React dashboard (never built or opened in a browser). Where a doc says "expected", it means "by design, not yet observed". See [testing.md](testing.md#what-has-and-has-not-been-verified).
