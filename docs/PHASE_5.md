# Phase 5 · Security Scanner

## Implementation plan and compatibility

Keep the existing private files, version IDs, owner checks, approval and integrity controls. Back up public tables before additive migrations from bade210e6c8b. Test in sieve_test. Queue version-bound work on extraction and run offline rules in a separate worker. Store masked evidence and separate review decisions. Start in monitor mode. Apply enforcement through memory eligibility so retrieval, context validation and historical reads agree. Use the existing sidebar, query client and development supervisor. Leave historical uploads untouched until explicit backfill.

## Installation and startup

Use the existing Windows runtime, pgvector installation and private storage. No new packages, model downloads, credentials or cloud services are required. For an upgrade from Phase 4, stop active writers and keep PostgreSQL available. Back up private files separately. The project backup command verifies a Windows account-bound data export. Keep it private.

```bash
cd ~/OneDrive/Desktop/SieveShodha/backend
py=.runtime/Scripts/python.exe
"$py" -m app.commands.backup &&
"$py" -m alembic upgrade head &&
"$py" -m alembic check
```

Normal startup after migration uses Git Bash.

```bash
cd ~/OneDrive/Desktop/SieveShodha
./scripts/start-dev.sh
./scripts/check-services.sh
(cd backend && .runtime/Scripts/python.exe -m app.commands.check_scanner)
(cd backend && .runtime/Scripts/python.exe -m app.commands.backfill_scans --dry-run)
```

Open [Scanner](http://localhost:5173/security-scanner) or [Swagger](http://127.0.0.1:8000/docs). The API listens on http://127.0.0.1:8000 and the configured database on 127.0.0.1 port 55432. Stop managed services with `./scripts/stop-dev.sh`. The scanner uses a separate worker. To run it manually use `.runtime/Scripts/python.exe -m app.scanner_worker` in backend. Restart both worker and API after changing scanner code.

Backfill is opt-in. Inspect counts before using `.runtime/Scripts/python.exe -m app.commands.backfill_scans --apply --batch 25` in backend. The operator command walks current versions in bounded transactions. It excludes inactive owners, rejected or blocked content, missing or incomplete processing and current partial results. Review partial results individually. Active jobs and already covered current versions are skipped. It does not change approval, enable enforcement or regenerate existing memories directly.

## Code and integration map

|Area|Files and responsibilities|
|---|---|
|New backend|app/scanner.py for authenticated operations, scanner_db.py for models, scanner_worker.py for supervision and execution|
|New services|app/services/security contains registry, content, comparison, orchestrator, risk and eligibility modules|
|Commands|app/commands/check_scanner.py, backfill_scans.py and evaluate_scanner.py|
|Migration|migrations/versions/404e76d44aad_scanner.py and updated migrations/env.py|
|Existing backend|app/main.py, catalog.py, worker.py, memories.py, services/memory.py, services/rag.py and commands/dev.py|
|New frontend|src/pages/Scanner.tsx, src/scanner.css and tests/scanner.spec.ts|
|Existing frontend|src/main.tsx, pages/Library.tsx, Memory.tsx, AI.tsx and tests/workspace.spec.ts|
|Test support|backend/isolated_browser.py, isolated_scanner_worker.py, tests/test_scanner.py and test_scanner_integration.py|
|Other updates|README.md, .env.example and the API, database, architecture and roadmap guides|

See [scanner operation](SECURITY_SCANNER.md), [built-in rules](SECURITY_RULES.md), [risk](RISK_SCORING.md), [review](SECURITY_REVIEW.md), [testing and database inspection](SCANNER_TESTING.md), [evaluation](SCANNER_EVALUATION.md) and [API](API.md).

## Boundaries

- All scanner processing is local. Original content is untrusted. The worker only reads managed targets. It never sends matched values to an external service. The existing approved document and memory viewers retain their normal authorized access to original material.
- The optional NLP provider is unavailable. Text checks are conservative, with limited English patterns and no OCR, visual hiding or embedded object analysis. Similarity is limited to available vectors and a recent comparison window. See the rules guide before interpreting negative results.
- Rule changes invalidate prior results. Existing documents require a deliberate rescan or backfill. The default profile is Full. A single issue on an active directly scanned memory can hold its whole version in Enforce.
- Reviewer reasons use predefined choices so they cannot become a secondary store of sensitive content. There is no free-form comment field or assignment queue. Owners and existing document administrators use the same access model as the library. No new chat access is granted.
- Large collections can make the impact preview, version summaries and repeated evidence revalidation expensive. The dashboard and activity charts are job counts, not a measure of corpus safety. Live updates use polling. No distributed load or long-running soak test was performed.
- This is local development functionality. Reassess coverage, source policy, concurrency and thresholds on a representative corpus before Phase 6. No firewall, recovery or deployment features were added.

## Local verification record

The existing project backup helper verified .local/backup-20261231-184855.dpapi immediately before the development migration. The earlier backup was .local/backup-20261231-180127.dpapi. Keep these protected archives private. Both development and isolated Alembic checks found no drift. User, document, version, memory and response counts matched before and after development upgrade. The development dry run identified one version requiring inspection. No backfill was applied. The development worker reported Monitor, nine available enabled checks, NLP off and zero queued, running or failed jobs.

The original full pytest run passed 36 tests in 340.93 seconds including the opt-in real Ollama test and the first four scanner tests. Additional cases brought scanner coverage to nine tests. Eight passed together on the final expanded run and one timed out in the document processor. That comparison test passed on its own rerun. In total 41 distinct backend tests passed across runs. The existing HTTPX TestClient deprecation warning remains. The real-model test checks transport and evidence workflows and does not require every answer to be correct.

The first Chrome suite passed five scenarios. Processing backlog delayed the AI test and a registry change superseded the in-flight manual scan. After draining test work and restarting isolated services, the AI, scanner and new administrator scenarios passed together. Eight distinct browser workflows passed across runs. The production frontend build passed with bundle size and dependency annotation warnings. The new scanner backend modules passed Ruff. Synthetic screenshots are under .local/scanner-overview.png, .local/scanner-dark.png and .local/scanner-mobile.png.

Unverified cases include a full scanner service outage with browser recovery, a live downgrade and recovery exercise, concurrent large-corpus load, every individual review reason and a dedicated browser scenario for every failure or retry state. Tests simulate lease loss, retry exhaustion and mid-generation revocation. These checks do not certify production readiness.
