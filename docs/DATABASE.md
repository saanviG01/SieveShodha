# PostgreSQL

PostgreSQL 17 is the development target. Compose creates the sieve database and user. Use a random hex POSTGRES_PASSWORD and set POSTGRES_PORT for the local binding. DATABASE_URL overrides the constructed SQLAlchemy URL and should use postgresql+psycopg. UPLOAD_DIR overrides storage/uploads. Keep the cluster and files private.

| Table | Purpose |
|---|---|
| users | Unique normalized email, Argon2 hash, active/admin flags and last login |
| documents | Owner, optional source, original filename, size, category, tags, manual status and separate scan status |
| knowledge_sources | Unique name per owner, notes, manual verifier and timestamp |
| document_reviews | Reviewer, decision and comments, cascading on document removal |
| refresh_sessions | Owner, rotating secret digest, expiry and persistence mode |
| user_settings | One preferences object per account |
| application_settings | Unique global configuration key |
| notifications | Owner, message and read flag |
| audit_logs | Optional actor, event, outcome and polymorphic target UUID retained after deletion |

All tables have UUID keys and timezone-aware timestamps. Calendar filters use UTC. Foreign keys and creation dates are indexed. Document and audit pages have ten rows. User and source selectors currently load the full permitted set.

Run Alembic from backend. Use `python -m alembic revision --autogenerate -m change` with the virtual environment active, inspect both directions and run `python -m alembic upgrade head`. Back up before schema changes. The initial downgrade removes all tables. The initial revision requires no extensions.

Future memory and embedding records can reference stable document and source UUIDs. Add pgvector through a reviewed migration when a model and embedding dimensions are chosen. No future tables or extensions are provisioned now.

## Phase 2 migration

Revision 26b03db02b35 follows 571dd5e51783. It adds eight tables. Source snapshots live in document_versions.provenance and metadata in extracted_contents.info as JSONB. Additional nullable columns attach source details, review versions, audit job/version IDs and notification links. The current version is the maximum number for a document. Partial unique indexes enforce one active job and one published extraction per version.

```mermaid
erDiagram
  users ||--o{ documents : owns
  knowledge_sources o|--o{ documents : supplies
  documents ||--o{ document_versions : retains
  document_versions ||--o{ document_reviews : receives
  document_versions ||--o{ integrity_checks : checks
  document_versions ||--o{ processing_jobs : queues
  processing_jobs ||--o{ processing_events : records
  processing_jobs ||--o| extracted_contents : publishes
  extracted_contents ||--o{ document_sections : locates
  extracted_contents ||--o{ document_chunks : partitions
  users ||--o{ processing_configurations : configures
```

## Safe upgrade from Phase 1

Stop writes. Take a verified pg_dump archive when client tools are installed and back up private files separately. On this Windows installation the embedded server lacks pg_dump. From backend, `.runtime/Scripts/python.exe -m app.commands.backup` creates a repeatable-read, Windows DPAPI protected archive of public tables with CSV headers under .local. It verifies the decrypted bytes under the current Windows profile. It contains sensitive records. Keep the account profile, archive and storage backup private. This local helper holds data in memory and requires the original migration files to reconstruct schema.

```bash
cd backend
py=.runtime/Scripts/python.exe
"$py" -m alembic current
"$py" isolated_migration.py upgrade head
"$py" isolated_migration.py check
"$py" -m alembic upgrade head
"$py" -m alembic check
"$py" -m app.commands.backfill_documents
```

Backfill locks one unversioned document at a time, preserves identity and private file reference, links its previous reviews and records the current source snapshot. File digests are computed at migration time. A missing file gets a failed state and no invented digest. Repeating the command skips already versioned records.

For rollback stop writes and restore a consistent pre-upgrade database and file backup into a separate location. For the local CSV archive, use app.commands.backup.protect with decode=True in the original Windows account, read the ZIP in memory, create an empty schema at the matching Alembic revision and COPY each CSV with header in foreign key order, skipping alembic_version. Verify counts, ownership and files before switching connections. Reconcile all newer uploads first. A schema downgrade drops Phase 2 history and cannot restore original file relationships after revisions. Never downgrade a populated installation in place.

For a local SQL session use `psql -h 127.0.0.1 -p 55432 -U sieve -d sieve -W` if psql is installed. Otherwise use the configured SQLAlchemy engine from backend without printing the connection URL.

```bash
.runtime/Scripts/python.exe -c 'from app.db import Session,Version; print(Session().query(Version).count())'
```

## Phase 3

Revision b36c3109d271 adds pgvector support, embedding_models, embedding_configurations, embedding_jobs, memory_entries, memory_versions, memory_events, retrieval_logs and retrieval_results. A memory entry is an immutable document segment with lifecycle fields. Its memory_versions rows store successive embedding generations. A partial unique index permits one published generation per entry.

Revision a2ad6037cefc adds memory_relationships. Each pair uses ascending memory UUID order, a unique constraint and a check disallowing self-links. Both foreign keys cascade when the associated passages are removed. The actor and JSONB evidence record the current decision. Memory events keep the transition history. Downgrading this revision drops decisions, so restore a tested backup in a separate location if recovery is needed.

## Phase 4 · bade210e6c8b

Six additive tables extend a2ad6037cefc. The generation row holds the question revision, response, prompt version, configuration snapshot, metrics, validation markers and activity. The unique chat and request pair prevents duplicate attempts. The manifest preserves source UUIDs without cascading source deletions into historical answers. Reads require live source resolution. Expiry and deletion cascade through the chat tree.

```mermaid
erDiagram
  users ||--o{ chat_sessions : owns
  users ||--o| chat_preferences : configures
  users ||--o{ llm_configurations : administers
  chat_sessions ||--o{ chat_response_generations : contains
  chat_response_generations ||--o{ response_memory_links : records
  chat_response_generations ||--o| response_feedback : receives
```

Before upgrading run the backup command in README and preserve private files separately. The Windows DPAPI export verifies decryption and covers public table data. It is not a complete cluster backup. On this installation all existing table counts matched after upgrade and alembic check was clean. Test upgrading and downgrading on an isolated copy. Rolling back with alembic downgrade a2ad6037cefc drops all Phase 4 data. Stop writers, take a new backup and export needed chats before considering rollback.

## Phase 5

Revision 404e76d44aad follows bade210e6c8b. scanner_workers stores heartbeats. scan_jobs holds the durable queue, scope and revision snapshot with one active job per target. scan_results is unique per job. scan_detector_runs and security_findings reference a result. finding_reviews records transitions. security_rules and scanner_settings append configuration versions. Built-in defaults apply before the first change. Batch membership uses scanner audit references. Cascading deletion follows document and memory ownership. Deleting a related version clears its optional reference.

Follow the Phase 5 backup instructions before upgrading. Test rollback only on a disposable copy. Downgrade to bade210e6c8b removes all eight scanner tables and their history. Preserve a protected backup first. No automatic backfill or approval changes occur during migration. See [inspection commands](SCANNER_TESTING.md).

## Phase 6 · Memory Firewall

Revision 6dac0226f100 follows 404e76d44aad. It adds firewall_settings, firewall_purposes, firewall_purpose_assignments, firewall_policies, firewall_policy_versions, resource_classifications, firewall_decisions, firewall_decision_policies, firewall_access_requests, firewall_access_grants and firewall_emergency_events. It adds nullable purpose and purpose_until plus a blank justification to chat_sessions. No legacy chat receives an assignment. Immutable versions and labels reject UPDATE and DELETE through database triggers. A publication switches a single active version number under a settings lock.

Revision 6dac0226f101 adds firewall_resources, which preserves an original version identity after document deletion. Its live pointer clears automatically. It adds decision traces and expiry, warning and revocation fields for grants. All identifiers follow the existing UUID convention. Times are timezone-aware.

For a read-only local inspection, open the authenticated administrator console or run the following from backend in Git Bash. The script uses the existing local configuration and returns no document text.

```bash
.runtime/Scripts/python.exe - <<'PY'
from app.db import engine
with engine.connect() as c:
    c.exec_driver_sql("SET TRANSACTION READ ONLY")
    for sql in [
        "SELECT mode, revision, retention FROM firewall_settings",
        "SELECT status, count(*) FROM firewall_policies GROUP BY status",
        "SELECT operation, evaluated, enforced, count(*) FROM firewall_decisions GROUP BY 1,2,3",
        "SELECT level, count(*) FROM resource_classifications GROUP BY level",
        "SELECT status, count(*) FROM firewall_access_requests GROUP BY status",
        "SELECT count(*) FROM firewall_access_grants WHERE revoked IS NULL AND expires > now()",
    ]:
        print(c.exec_driver_sql(sql).all())
PY
```

Classification counts above include history. To roll back behavior, disable a policy or republish a saved definition as a new version. Schema downgrades lose Phase 6 records and can be refused when historical resources no longer have live versions. Do not downgrade a populated installation in place. Stop writers, retain a protected backup and matching file snapshot and test restoration into a separate database with the matching schema and Windows account. The application backup is an account-bound table-data archive, not a complete cluster or private-file backup.

## Phase 7 · 7dac0226f102

The migration follows 6dac0226f101. dependency_analysis_jobs references the requesting user and optional purpose. It stores the original session UUID without a cascading reference so expired sessions cannot restart work. JSONB stores validated query inputs. A token and expiry protect lease ownership. Indexes cover status and expiry, owner and creation, individual foreign keys and creation time. ix_dep_generation indexes the generation string inside response_memory_links.manifest. No edge copies, transcripts or vectors are stored in this table.

Run the [operator inspection](DEPENDENCY_RECONCILIATION.md) or inspect only aggregate state in an authorized SQL session.

```sql
SELECT version_num FROM alembic_version;
SELECT status, count(*) FROM dependency_analysis_jobs GROUP BY status;
SELECT indexname FROM pg_indexes WHERE indexname LIKE 'ix_dep%';
```

A downgrade removes the jobs and reverse attribution index. Never downgrade populated development data in place. Preserve the Windows account-bound backup and private file snapshots separately. Follow the earlier restore procedure in a separate database at the matching revision.
