# PostgreSQL vector storage

The existing embedded Windows server is PostgreSQL 17.12 x64 in .local/node_modules/@embedded-postgres/windows-x64/native. The installed vector extension is 0.8.2. The original distribution excluded development headers. For this installation the PostgreSQL 17.12-1 Windows x64 EDB binary archive supplied matching headers and postgres.lib. Its postgres.exe SHA-256 matched the project distribution. The pgvector v0.8.2 upstream source was compiled with MSVC 14.44 and Windows SDK 10.0.26100. Only vector.dll, vector.control and vector--0.8.2.sql were added to lib and share/extension. No database files were moved. Keep a private copy of the extension files before reinstalling the embedded runtime. Never mix PostgreSQL majors.

For another Windows installation, use the official pgvector source and an x64 Visual Studio developer prompt. Set PGROOT to the matching full PostgreSQL 17 installation with server headers and postgres.lib, then run nmake /F Makefile.win and nmake /F Makefile.win install in the source directory. Enable the extension as a DBA before migrating a restricted role. Fresh Compose deployments use pgvector/pgvector:pg17 and retain the named volume.

Connect with psql -h 127.0.0.1 -p 55432 -U sieve -d sieve -W when psql is available. The setup script also verifies these operations using the configured SQLAlchemy connection.

```sql
SELECT current_database(),version();
SELECT default_version,installed_version FROM pg_available_extensions WHERE name='vector';
CREATE EXTENSION IF NOT EXISTS vector;
SELECT extversion FROM pg_extension WHERE extname='vector';
BEGIN;
CREATE TEMP TABLE vector_probe (v vector(2));
INSERT INTO vector_probe VALUES ('[1,0]');
SELECT vector_dims(v),1-(v <=> '[1,0]'::vector) FROM vector_probe;
ROLLBACK;
SELECT indexname,indexdef FROM pg_indexes WHERE tablename IN ('memory_versions','memory_entries');
EXPLAIN SELECT id FROM memory_versions WHERE active ORDER BY vector <=> (SELECT vector FROM memory_versions LIMIT 1) LIMIT 10;
```

The observed small-fixture plan was a sequential scan and cosine sort. Exact retrieval uses vector(384), active-generation uniqueness, B-tree scope and relationship indexes and a GIN expression index for text. No approximate index is used. Evaluate recall and filtered candidate coverage before considering HNSW with vector_cosine_ops.
