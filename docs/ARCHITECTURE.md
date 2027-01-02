# Architecture

The React application uses React Router for page selection, TanStack Query for server state and Axios for cookie-based requests. Shared UI primitives include a customized shadcn/ui button and Radix dialogs. The design tokens live in frontend/src/style.css. Authentication uses React Hook Form and Zod. Recharts is loaded with the dashboard.

The FastAPI entry point installs origin and header checks, response headers, CORS and error handling. app/auth.py resolves the current account from a signed access JWT and the live session table. Access lasts 15 minutes. The rotating refresh secret is stored as a digest. Sessions expire after 12 hours or 30 days with Remember me. Logout revokes the session. Password changes revoke all sessions. The authentication limiter allows 20 attempts per client address per minute per process. Restrict direct API access behind a trusted proxy if forwarding client addresses.

app/library.py owns documents, reviews and knowledge sources. Both list and object queries enforce ownership. A document can only reference a source of its owner. Changing document metadata resets manual review. Editing a source clears its verification. app/operations.py handles dashboards, administration, preferences, audit exports and notifications. Audit entries are inserted in the same database transaction as changes. Events contain identifiers and fixed descriptions. User-supplied content is excluded from CSV.

app/storage.py stores files by generated UUID, independent of the download filename. A future cloud adapter should provide put, remove, ready and an authenticated download stream to replace FileResponse. File writes and database commits are separate operations. Upload errors attempt cleanup. A crash or failed deletion can leave orphan files. Reconcile storage against private storage keys and back up files together with the database.

Batches run sequentially. Metadata applies to all files. Cancel aborts the current transport and skips remaining files. A request already committed by the server stays saved. TXT supports bounded encoding detection. PDF parsing and encryption checks run after upload. DOCX must contain a document part and content type, with no VBA project, at most 2,000 entries and up to 64 MiB expanded. These checks do not establish file safety.

## Phase 2

See [processing](DOCUMENT_PROCESSING.md) for the supported encodings, archive checks and worker-side parsing. Reconcile storage against document_versions.storage_key after backfill. API routes in app/processing.py use owner-scoped lookups, version services, public projections and a PostgreSQL queue. Worker processes share the database and storage. The parser receives file bytes through stdin and an allowlisted environment.

## Phase 5

The Phase 2 publication transaction inserts a job. The separate scanner supervisor claims work using PostgreSQL and starts bounded local children. A child loads authorized input, closes its read session, hashes the original and runs deterministic checks. It then locks the target and checks lease and signature before publishing the detector runs, masked findings and assessment together. The API reads authorized projections. The existing memory eligibility function feeds both embedding publication and retrieval. Phase 4 reuses it when resolving references before and during generation, at publication, on historical reads and on export. The response inspector shows the live security decision. See [workflow and limitations](SECURITY_SCANNER.md).

## Phase 6

The in-process batch evaluator reads shared PostgreSQL settings, policy versions, source eligibility and assignment data. It intersects authorized version and memory type before ranking and rechecks at publication. See [Memory Firewall](MEMORY_FIREWALL.md).

## Phase 7

The [dependency engine](PHASE_7.md) queries narrow PostgreSQL frontiers, authorizes the endpoints and performs bounded breadth-first traversal. Directed cycle checks use indegrees. The application lifespan runs the leased consistency queue in a worker thread. Cytoscape and the accessible tables consume the same authorized projection. Traversal does not need Ollama.
