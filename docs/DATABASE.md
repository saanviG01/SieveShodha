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
