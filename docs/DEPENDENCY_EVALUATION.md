# Local measurements · 2 January 2027

Backups backup-20270102-104800.dpapi and backup-20270102-105951.dpapi passed the existing Windows DPAPI round-trip check before development migration. These are public table exports. They do not include private files or prove disaster recovery. Development counts before and after were 2 users, 2 documents, 2 versions, 0 memories, 0 embedding generations and 0 responses. No byte-for-byte comparison was made. Both isolated and development Alembic checks reported no new upgrade operations. The development dry run reported a valid index and zero proposed updates on zero segment or manifest rows.

## Engine observations

The synthetic benchmark added sections to a single processed text fixture in a transaction rolled back at the end. Each cell lists elapsed milliseconds, SQL statements and serialized JSON bytes. Memory is process RSS in MiB after the measurement. One observation per case, including authorization and impact aggregation, excluding HTTP, JSON serialization time and browser rendering. This measures high section fan-out rather than independent files, vectors, scanner links or conversations.

| Added sections | One hop | Forward with impact | Reverse | Reverse path to document | RSS |
|---:|---|---|---|---|---:|
| 100 | 90 / 30 / 97992 | 41 / 31 / 97977 | 45 / 37 / 4279 | 39 / 37 / 5321 | 238 |
| 1,000 | 44 / 30 / 142815 | 48 / 30 / 142815 | 34 / 37 / 4279 | 35 / 37 / 5321 | 240 |
| 5,000 | 52 / 30 / 142815 | 45 / 30 / 142815 | 35 / 37 / 4279 | 35 / 37 / 5321 | 246 |

The smaller forward run returned 103 records. Larger runs stopped at 150 with partial coverage. The reverse and path cases reached four records. Results predate final metadata and ranking refinements. They are not throughput or percentile estimates. The separate synthetic university test later measured 163 ms for document-to-response paths, 148 ms for response lineage, 139 ms for JSON export and 130 ms for unavailability simulation via TestClient. This case used real MiniLM embeddings and a deterministic local answer stub. The pre-existing full suite separately exercises real Ollama.

## Test record

The first two dependency cases passed separately. The initial combined backend run passed 53 cases. The expanded standalone five-case suite passed in 28.43 s, including index reconstruction and reapplication in a rolled-back transaction. Chrome initially waited for a download of a pending document, which the server correctly refused. The updated workflow verifies refusal and then a successful download after isolated approval. All 11 Chrome workflows passed together in 4.0 minutes, including ten previous workflows and the dependency console. The frontend production build passed with Rollup annotation and chunk-size warnings.

See [testing steps](DEPENDENCY_TESTING.md) and [scope limitations](PHASE_7.md).

The expanded combined run passed 56 backend tests with zero failures and zero skips in 331.51 seconds. This includes the 51 existing tests with additional graph assertions in the memory and firewall workflows. FastAPI emitted one Starlette TestClient deprecation warning. The combined browser suite passed before the last dashboard, filter and graph presentation changes. No VS Code GUI actions or production load tests were run.

The final isolated Chrome recheck passed one of one in 13.2 seconds after the last UI edits. It covered the recent document list, table filtering, document deep link, blocked and approved export, forward and reverse views, path selection, impact simulation, consistency, timeline and mobile dark theme. Synthetic screenshots are in .local/dependencies7.png and .local/dependencies7-mobile.png. The running API advertised version 7.0 with 13 dependency paths, 17 node types and 33 relationship names. Both Swagger and the frontend dependency route returned HTTP 200. Git Bash startup and the service check confirmed PostgreSQL, pgvector 0.8.2, processing, embedding and scan workers, API, frontend, Ollama and Qwen readiness. A final Python style pass simplified one equivalent policy condition and formatted test assertions. Ruff passed on the new Python modules.
