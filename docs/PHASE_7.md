# Phase 7 · Advanced memory dependency analysis

**Local evaluation only. General rollout and Phase 8 sign-off remain pending.** Open [Memory Dependencies](http://localhost:5173/memory-dependencies) in the existing authenticated workspace.

## Readiness on 2 January 2027

The Phase 6 checks agreed on Monitor revision 1. There were nine enabled purposes, two users without a purpose, two unclassified current documents, zero active policies, zero grants, zero emergencies, zero active chats and no observed retrieval checks. One scanner result needed attention, one finding was Open and there were no mandatory holds. A separate aggregate query found zero active administrators. A zero predicted withholding count has no predictive value without observations.

No accounts, policies, settings, assignments, classifications or grants were changed for rollout. Existing Monitor-authorized metadata is available locally. There were no development memory, generation or response rows to demonstrate historical usage. All workflow testing used isolated data.

Before normal use, the operator must establish an authorized administrator through the existing governance process, review the open finding and scan freshness, classify both current documents, and assign only the required purposes. Publish scoped maintenance and interactive rules for the intended versions. Include MEMORY_VIEW and MEMORY_GRAPH_VIEW, both search operations where applicable, the required chat operations and only intended export permissions. Review Restricted grants separately. Simulate the target roles and purposes, verify grant expiration and revocation, check actual retrieval observations and re-run readiness. Keep the decision to enable Enforce separate from migration.

## Implementation inventory

| Area | Files under the project root |
|---|---|
| HTTP and storage | backend/app/dependencies.py, dependency_db.py, migrations/versions/7dac0226f102_dependencies.py under backend |
| Graph service | backend/app/services/dependencies/{__init__,types,permissions,edges,engine,jobs}.py |
| Operator tools | backend/app/commands/{check_dependencies,dependency_readiness,reconcile_dependencies}.py |
| Lifecycle and migration integration | backend/app/main.py, backend/app/commands/dev.py, backend/migrations/env.py, .env.example |
| React | frontend/src/pages/Dependencies.tsx, DependencyGraph.tsx and frontend/src/dependencies.css |
| Existing UI integration | frontend/src/main.tsx, shared.tsx and pages/{AI,Dashboard,Firewall,Library,Memory,MemoryGraph,Scanner}.tsx |
| Verification | backend/tests/test_dependencies.py, test_dependency_history.py, existing test_memory.py and test_firewall.py, backend/benchmark_dependencies.py and frontend/tests/dependencies.spec.ts |

No dependency installations, model replacements, new external services or lockfile changes were required. The schema uses a PostgreSQL expression index and one durable job table. The application retains the original Phase 3 graph and links to expanded exploration. Existing authenticated screens supply document, version, memory, finding and response roots.

## Local operation

From Git Bash use the following commands for an already migrated installation. VS Code tasks use the same Python supervisor. For a different installation review [database preparation and recovery](DATABASE.md) and take verified data and file backups before applying migrations.

```bash
cd ~/OneDrive/Desktop/SieveShodha
./scripts/start-dev.sh
./scripts/check-services.sh
(cd backend && .runtime/Scripts/python.exe -m app.commands.check_dependencies)
# When finished
./scripts/stop-dev.sh
```

The [frontend](http://localhost:5173), [backend health](http://127.0.0.1:8000/api/v1/health) and [OpenAPI](http://127.0.0.1:8000/docs) use the existing ports. The development database is sieve on loopback port 55432. Use only sieve_test for automated fixtures.

## Implementation and limits

The registry contains 17 record types. Citations and conversation references are metadata on authorized evidence links and responses. Frontier queries follow indexed references. Authorization is checked before adding neighbors to the next layer. A visited map gives shortest depth. A separate queue enumerates bounded simple paths, preserving alternative evidence edges. A directed indegree check ignores symmetric associations. There is no graph database or global vector load.

The API lifespan polls for jobs every four seconds. Workers use SKIP LOCKED, a 45-second renewable lease, token checks and at most three claims. Cancellation is cooperative between BFS layers. Completed jobs retain inputs and status, never a frozen graph. Idle cleanup prunes terminal metadata in batches of 100 after DEPENDENCY_JOB_DAYS, default 30. Interactive and background projections have the same limits. DEPENDENCY_SECONDS defaults to eight, clamped to 1–30, with an additional five-second SQL statement limit. The elapsed budget is cooperative. File hashing, authorization, candidate evaluation and individual queries can overrun it.

- Summaries and rankings describe the selected authorized neighborhood. They do not provide installation-wide analytics or a saved time series. Table security filters are local display controls. Exports cover the server query.
- The timeline uses available creation, completion, memory, classification and publication events. It cannot reconstruct unrecorded delivery times. Hidden history is omitted. Broader unresolved history counts are for the local operator only.
- Consistency checks cover selected joins, provenance presence, missing generations and directed cycles. No persistent issue assignment, notification workflow or exhaustive historical evidence audit is provided.
- Large requests are truncated. No unbounded jobs, prepared large export files, PNG downloads or per-branch persistent layouts are implemented. Reopening a check recalculates it. The UI shows job states and attempts, without a percentage.
- Some authorization work is per resource, especially private response resolution and file integrity. High-fan-out searches and multi-user contention need further measurement. There is no production hardening or multi-worker fault certification.

## Guides

[Relationship reference](MEMORY_DEPENDENCIES.md) · [Knowledge lineage](KNOWLEDGE_LINEAGE.md) · [Graph controls](DEPENDENCY_GRAPH.md) · [Impact](IMPACT_ANALYSIS.md) · [Permissions](DEPENDENCY_AUTHORIZATION.md) · [Operator repair](DEPENDENCY_RECONCILIATION.md) · [Manual and automated verification](DEPENDENCY_TESTING.md) · [Evaluation](DEPENDENCY_EVALUATION.md)
