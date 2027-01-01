# SieveShodha Phase 2 handoff

## Running locally

Use `./scripts/start-dev.sh` in Git Bash at the repository root. The [frontend](http://localhost:5173), [API health](http://127.0.0.1:8000/api/v1/health), [Swagger UI](http://127.0.0.1:8000/docs) and [OpenAPI schema](http://127.0.0.1:8000/openapi.json) responded with HTTP 200. The API origin is http://127.0.0.1:8000. The frontend proxies /api. Stop and check commands are in the [README](../README.md). Existing independently started processes remain outside stop-script control.

[Phase 2 overview](PHASE_2.md) covers the system and limits. The [worker guide](WORKER_SETUP.md) describes claiming, monitoring, timeouts, cancellation and recovery. [Document processing](DOCUMENT_PROCESSING.md) covers extractors, normalization, location units and chunking. See [version history](VERSIONING.md), [source traceability](PROVENANCE.md) and [integrity verification](INTEGRITY.md) for the data model and interpretation. [API reference](API.md) lists endpoints and authorization. [Database guide](DATABASE.md) includes local SQL access, ER diagram, backfill and rollback. [Roadmap](ROADMAP.md) covers Phase 3.

## Migration and dependencies

The PostgreSQL 17 sieve database at 127.0.0.1 port 55432 advanced from 571dd5e51783 to 26b03db02b35 after migration testing on sieve_test and Windows current-user encrypted table exports under the ignored .local directory. The live schema check reported no pending operations. Backfill created one Version 1 with its existing file key. A repeat created zero. The worker published one extraction and one chunk with integrity Match. The original file, document ID and manual review records were retained. The legacy fingerprint and source capture document the migration-time state.

New direct runtime dependencies in backend/.runtime are python-docx 1.2.0, charset-normalizer 3.5.3, nltk 3.10.4 and psutil 7.2.2. Additional installed dependencies are cloudpickle 3.1.3, joblib 1.6.0, lxml 6.2.1, regex 2026.12.32 and tqdm 4.70.2. pypdf, defusedxml and the frontend libraries were already present. The provenance viewer uses existing React, CSS and Lucide components. No external broker, model or tokenizer downloads are required at runtime.

## Verification

- Backend pytest passed 26 tests, including the 14 existing cases. Tests cover PDF and DOCX fixtures, Unicode and encoding errors, chunk boundaries, duplicate privacy, permission checks, concurrent claims and uploads, restoration, failure preservation, checks, backfill and recovery. The process restart case exits after claiming a job, advances its heartbeat into the stale range in the isolated database and launches another Python process. Starlette emitted an httpx TestClient deprecation warning.
- Playwright used Chrome with the isolated Vite frontend, FastAPI, Python worker, PostgreSQL test database and private test upload directory. Four workflows cover Phase 1, Phase 2 and administrator actions.
- TypeScript and Vite production build passed. Rollup emitted non-blocking warnings about Zod comments.
- Live service checks included the Git Bash scripts, worker stop and restart, persisted result counts, Alembic and HTTP checks. PostgreSQL remained online. No cold restart of the existing cluster or destructive rollback was attempted.
- Visual evidence is stored locally in .local/phase2-{queue,provenance,comparison,reader,chunks,integrity}.png. Only test documents are shown. These are intentionally excluded from Git.

## File inventory

### Modified

- [README.md](../README.md)
- [backend/app/common.py](../backend/app/common.py)
- [backend/app/db.py](../backend/app/db.py)
- [backend/app/library.py](../backend/app/library.py)
- [backend/app/main.py](../backend/app/main.py)
- [backend/app/operations.py](../backend/app/operations.py)
- [backend/app/responses.py](../backend/app/responses.py)
- [backend/app/storage.py](../backend/app/storage.py)
- [backend/requirements.lock](../backend/requirements.lock)
- [backend/requirements.txt](../backend/requirements.txt)
- [docs/API.md](../docs/API.md)
- [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md)
- [docs/DATABASE.md](../docs/DATABASE.md)
- [docs/ROADMAP.md](../docs/ROADMAP.md)
- [frontend/src/main.tsx](../frontend/src/main.tsx)
- [frontend/src/pages/Account.tsx](../frontend/src/pages/Account.tsx)
- [frontend/src/pages/Dashboard.tsx](../frontend/src/pages/Dashboard.tsx)
- [frontend/src/pages/Library.tsx](../frontend/src/pages/Library.tsx)
- [frontend/src/shared.tsx](../frontend/src/shared.tsx)
- [frontend/src/style.css](../frontend/src/style.css)

### Added

- [.gitattributes](../.gitattributes)
- [backend/app/catalog.py](../backend/app/catalog.py)
- [backend/app/commands/backfill_documents.py](../backend/app/commands/backfill_documents.py)
- [backend/app/commands/backup.py](../backend/app/commands/backup.py)
- [backend/app/commands/dev.py](../backend/app/commands/dev.py)
- [backend/app/processing.py](../backend/app/processing.py)
- [backend/app/services/chunking.py](../backend/app/services/chunking.py)
- [backend/app/services/extraction.py](../backend/app/services/extraction.py)
- [backend/app/services/fingerprint.py](../backend/app/services/fingerprint.py)
- [backend/app/services/parser.py](../backend/app/services/parser.py)
- [backend/app/services/policy.py](../backend/app/services/policy.py)
- [backend/app/services/versions.py](../backend/app/services/versions.py)
- [backend/app/worker.py](../backend/app/worker.py)
- [backend/isolated_migration.py](../backend/isolated_migration.py)
- [backend/isolated_worker.py](../backend/isolated_worker.py)
- [backend/migrations/versions/26b03db02b35_processing.py](../backend/migrations/versions/26b03db02b35_processing.py)
- [backend/tests/test_processing.py](../backend/tests/test_processing.py)
- [docs/DELIVERY.md](../docs/DELIVERY.md)
- [docs/DOCUMENT_PROCESSING.md](../docs/DOCUMENT_PROCESSING.md)
- [docs/INTEGRITY.md](../docs/INTEGRITY.md)
- [docs/PHASE_2.md](../docs/PHASE_2.md)
- [docs/PROVENANCE.md](../docs/PROVENANCE.md)
- [docs/VERSIONING.md](../docs/VERSIONING.md)
- [docs/WORKER_SETUP.md](../docs/WORKER_SETUP.md)
- [frontend/src/pages/Compare.tsx](../frontend/src/pages/Compare.tsx)
- [frontend/src/pages/Content.tsx](../frontend/src/pages/Content.tsx)
- [frontend/src/pages/Processing.tsx](../frontend/src/pages/Processing.tsx)
- [frontend/tests/processing.spec.ts](../frontend/tests/processing.spec.ts)
- [scripts/check-services.sh](../scripts/check-services.sh)
- [scripts/start-dev.sh](../scripts/start-dev.sh)
- [scripts/stop-dev.sh](../scripts/stop-dev.sh)
