# Measured evaluation · 1 January 2027

## Verification record

* The isolated PostgreSQL migration and Alembic check passed. Development was upgraded after protected backups. The existing Git Bash start and check scripts reported all local services available, including pgvector 0.8.2 and qwen2.5:1.5b.
* The full pytest run with REAL_CHAT enabled passed 51 tests in 217.78 seconds. Starlette reported a TestClient deprecation warning. The run includes scanner and ownership regressions, synthetic grants, time changes, immutable history, emergency restrictions, search, graph and chat publication checks. The revocation test changes the assignment during a controlled model callback. The separate real-model test exercises local transport and citations.
* The ten-scenario Playwright run passed eight scenarios and found two failures. The release form could submit a stale revision immediately after emergency activation. An administrator's document eligibility screen timed out while checking the wider library. The form now reads the revision from its own settings snapshot and document checks narrow the database query first. A fresh run of both firewall scenarios and the memory scenario passed all three in 1.4 minutes. All ten distinct browser scenarios passed across runs. This was not a single clean ten-case run.
* The final TypeScript and Vite production build passed. Vite reported dependency annotation and large chunk warnings. Ruff passed on the new firewall service, models, router and commands. The test access and browser screenshots use synthetic accounts and records.

The checks do not cover every rule permutation, multiple simultaneous policy publishers, a forced database outage during audit writes, every time-zone boundary, or a production-sized corpus. There was no destructive downgrade or production security certification.

After narrowing the document and memory queries and reusing display metadata, a final focused backend run passed 13 tests in 62.18 seconds. It covered test_firewall.py, test_memory.py and test_chat.py::test_access. This count overlaps the full suite.

## Timing

Measurements use local Windows PostgreSQL, one synthetic approved document, the same SQLAlchemy session and the existing private test storage. The benchmark alternates the existing memory eligibility function with a fresh firewall batch and a single authorized MEMORY_VIEW evaluation, including eligibility, scanner evaluation, classification, purpose lookup and a matching policy. Timing uses perf_counter_ns and inclusive percentiles.

|Measurement|Samples|Median ms|p95 ms|
|---|---:|---:|---:|
|Existing eligibility|50|3.8763|4.90654|
|Full batch with decision recording off|50|19.12385|23.06755|
|Decision timer inside the mixed workflow|37|11.492|19.533|

The first two rows differ by 15.25 ms at the median. The last row uses the persisted per-operation timer. It excludes initial batch setup and includes some reuse of version checks. These are not end-to-end request times. Results do not establish throughput, cold-start performance or a large-collection latency bound. File hashing, scanning, decision inserts, concurrent workers and the size of an administrator's authorized corpus all affect cost.

The existing six-query synthetic semantic regression reported reciprocal rank at three of 1.0 and recall of 1.0 with 182–197 ms searches. The local Qwen evaluation matched 11 of 13 expected answer checks. The transport test does not require every response to be correct. A multi-part question omitted one requested fact and the separate conflicting-source probe produced one supported quote instead of identifying the conflict. Access control does not resolve these answer-quality limitations.
