# Retrieval and generation

The FastAPI router checks the JWT, refresh session, active account, chat owner, question and selected scope. A request UUID prevents replay within a conversation. A PostgreSQL advisory lock serializes admission. The existing Phase 3 retrieve function records ranked results, scores and timing. Semantic search uses local MiniLM and pgvector, keyword search uses PostgreSQL text search and hybrid uses reciprocal rank fusion. The stricter configured semantic minimum applies.

The scope intersects the existing memory query. Its checks include ownership or the existing administrative grant, active generation, embedding revision, current content and version, manual approval, processing, original file integrity and the current source verification rule. Revalidation repeats at generation, during long inference, at publication and on read. Sessions are private even between administrators.

A pronoun and continuation heuristic can add bounded earlier user questions after rechecking their evidence. Previous model output is never used as evidence. Search takes the first 500 characters plus up to 180 from the previous question. The full current question enters the model budget. Regenerations start fresh retrieval.

The extractive-1 template is a separate system message. Data enters as JSON. The selector prioritizes a first passage per document, removes exact duplicates and tries up to five fitting passages from ten candidates by default. Input estimates count UTF-8 bytes plus 192 for framing. Output has a separate reserve. An oversized passage is excluded whole.

HTTPX reads local NDJSON. Browser Fetch receives real stage and chunk-count updates. Raw provisional content stays on the server until quote and authorization checks finish. The browser fetches the saved response through the same owner checks. Abort and explicit cancellation stop provider work, with final status guarded by a row lock.
