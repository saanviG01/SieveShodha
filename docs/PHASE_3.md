# Phase 3 · Local knowledge retrieval

## Use the application

1. Run `./scripts/start-dev.sh` from the project root in Git Bash. Use `./scripts/check-services.sh` to check the dashboard, PostgreSQL, API and workers. A worker can be starting while its model loads.
2. Open [Documents](http://localhost:5173/documents), upload a file and wait for processing to complete. Verify file integrity. An administrator reviews the current version. Public signup does not assign this role.
3. Choose Generate memory on an approved document and watch Embedding Jobs. Each published passage links to the exact document version and extracted location. An administrator can enable automatic generation or require verified sources in Embedding Models.
4. Open [Memory Library](http://localhost:5173/memory-library) in table or card view. Review an entry and follow Original text. Explore opens its bounded graph. Find another passage by title or text. Compare, confirm or dismiss a suggested link.
5. Try [Semantic Search](http://localhost:5173/semantic-search). Compare semantic, keyword and hybrid modes. Search returns source passages. Similarity indicates proximity in the model's vector space. Always check the underlying source.
6. Use Retrieval Logs to inspect ranking and export filtered requests. Use Memory Timeline to review changes by event, source, document and UTC date. Administrator requester filters use the selected user's visible records.

## Installation and operations

The current Windows workspace uses .runtime/Scripts/python.exe in backend. For fresh installs see [README](../README.md), [PostgreSQL and pgvector](VECTOR_DATABASE.md) and [model setup](EMBEDDINGS.md). Install the locked dependencies, enable the extension and back up the existing database and private files before migrations.

From Git Bash in the repository root after installing dependencies and starting PostgreSQL:

```bash
cd backend
py=.runtime/Scripts/python.exe
"$py" -m alembic current
"$py" -m alembic upgrade head
"$py" -m alembic check
"$py" -m app.commands.backfill_documents
"$py" -m app.commands.backfill_memories --dry-run
cd ..
./scripts/setup-embeddings.sh
./scripts/start-dev.sh
./scripts/check-services.sh
```

Only after review, use `.runtime/Scripts/python.exe -m app.commands.backfill_memories --apply` from **backend**. This enqueues eligible, unprocessed versions. To stop managed development services run `./scripts/stop-dev.sh` from the root.

## Implementation map

- [Lifecycle rules](MEMORY_LIFECYCLE.md) and [memory engine](AI_MEMORY_ENGINE.md) describe eligibility and publication. The code lives in app/services/memory.py, app/memory_worker.py and app/memory_db.py.
- [Retrieval](RETRIEVAL.md) and [search](SEMANTIC_SEARCH.md) describe app/services/retrieval.py. The endpoints in app/memories.py are listed in [API](API.md).
- [Graph review](MEMORY_EXPLORER.md) describes the Cytoscape graph in MemoryGraph.tsx. Memory.tsx and MemoryPanels.tsx provide the remaining memory screens.
- [Database](DATABASE.md) describes how passages, embedding generations and relationship decisions are stored. The current migration is a2ad6037cefc.
- [Testing instructions](../README.md#tests) cover the separate test database. Use backend/tests/test_memory.py for the CPU model and pgvector checks and frontend/tests/memory.spec.ts for browser coverage. Stop the test workers before running pytest because they compete for the same jobs.

## Scope and limits

The provider is pinned to one MiniLM revision, 384 dimensions and a 256-token input window including special tokens. Embedding generation splits long content. Counts for newly published segments include tokenizer special tokens. Historical rows retain the information recorded at creation. The system supports exact vector queries and one-hop exploration. There is no live model switching, HNSW benchmarking or generative answering. Model storage and CPU needs vary by device. Vector bytes measure the PostgreSQL column payload, excluding indexes, model files and table overhead.

The six-question English test is a regression check, not a general accuracy estimate. Search may include weak matches with the default threshold. Startup latency includes the local model load. Request metadata can identify users even without search text. Keep PostgreSQL, the model cache and uploads in protected storage. Use a nonsynced data directory for real private material. Review access, retention and parser isolation before a public deployment.
