# Glossary

| Term | Meaning in this project |
|---|---|
| **RAG** (retrieval-augmented generation) | Find relevant text first, then ask the language model to answer using only that text. Reduces made-up answers and lets you update knowledge without retraining |
| **LLM** | The large language model that writes the reply (via Groq) |
| **Embedding** | A list of numbers (1536 here with OpenAI `text-embedding-3-small`) that represents the meaning of a text. Similar meanings give similar numbers |
| **Vector database** | A database that finds the stored embeddings closest to a query embedding. Here: MongoDB Atlas Vector Search |
| **Cosine similarity / score** | How close two embeddings are, from about 0 (unrelated) to 1 (same meaning). `MIN_EVIDENCE_SCORE` and `MIN_CONTEXT_SCORE` are on this scale |
| **Chunk** | A small piece of a page or document (up to ~1000 characters) that is embedded and stored as one record |
| **Overlap** | Text repeated between neighbouring chunks (~150 characters) so ideas split at a boundary are not lost |
| **Passage** | A chunk returned by a search, with its score and source |
| **Knowledge base** | The set of chunks in the `kb_chunks_v2` collection |
| **Evidence gate** | The rule that the bot only answers from the knowledge base if the best passage scores at least `MIN_EVIDENCE_SCORE` |
| **Context** | The passages placed in the prompt for the model to use |
| **Prompt injection** | Text that tries to override the bot's rules ("ignore previous instructions"), typed by a user or hidden in a page or image |
| **Guardrail** | A check on input before the model, or on output after it |
| **Hallucination** | The model stating something that is not supported by the provided sources |
| **LangGraph** | The library that runs the pipeline as a graph of steps (nodes) with conditional routing |
| **Node** | One step in the graph, for example `retrieve` |
| **State** | The data passed from node to node (question, passages, answer, outcome…) |
| **Outcome** | The label for how a request ended: `answered`, `no_info`, `blocked`… See [flow.md](flow.md#outcomes) |
| **Session token** | A signed, expiring string that lets a browser use the API. Not a login |
| **HMAC** | A signature made with a secret key; proves the token was issued by this server and not altered |
| **Rate limit** | Maximum requests allowed in a time window |
| **Daily budget / cap** | Maximum LLM calls per day across everyone; protects against runaway cost |
| **Fixed window** | Counting requests in consecutive blocks of time (for example each minute). Simple, but allows a burst across a block edge |
| **TTL** | Time to live: how long a stored value is kept before it expires |
| **Answer cache** | Stored replies to identical first-turn questions, so repeats cost nothing |
| **KV store** | Key-value store: simple `get/set/incr` storage. Redis or process memory |
| **Circuit breaker** | After repeated failures, stop calling the broken service for a while. `ResilientKV` does this for Redis |
| **CSP** | Content-Security-Policy: a browser header restricting where scripts, images and frames may load from |
| **CORS** | Browser rule about which websites may call your API |
| **STT / TTS** | Speech-to-text (voice input) / text-to-speech (spoken reply) |
| **Lazy import** | Importing a heavy library only when first needed, so tests and tools run without it installed |
| **Dry run** | Run a script without writing anything, to see what it would do |
| **Recall@k** | In evaluation: the share of test questions where the expected content appears in the top k results |
