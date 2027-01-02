# SieveShodha

[Phase 6 Memory Firewall](docs/PHASE_6.md) adds local purpose controls, classification, policy simulation, decisions, grants and emergency restrictions. Review the upgrade guide before starting an existing installation. The default is Monitor. Open [Memory Firewall](http://localhost:5173/memory-firewall) after sign-in.

AI Memory Security and Recovery Platform · [Phase 7 local evaluation](docs/PHASE_7.md)

Manage private documents, track source provenance and review activity. The dashboard reads PostgreSQL. Local MiniLM embeddings support semantic and hybrid retrieval from approved passages. AI Assistant uses locally verified quotations. [Security Scanner](docs/PHASE_5.md) runs offline in Monitor by default. Review decisions and source verification are manual.

## Run from VS Code on Windows

Open the SieveShodha folder in VS Code. On a configured installation, choose **Terminal → Run Task → SieveShodha: Start localhost**. Open [the app](http://localhost:5173). Use **SieveShodha: Check services** to verify the local stack and **SieveShodha: Stop localhost** to stop managed processes. These tasks run the same launcher as the Git Bash scripts.

If VS Code previously selected a different interpreter, use **Python: Select Interpreter** and choose `backend/.runtime/Scripts/python.exe`.

## Local security scanner

For an existing installation, follow [Phase 5 upgrade and startup](docs/PHASE_5.md). Open [Security Scanner](http://localhost:5173/security-scanner). See [workflow](docs/SECURITY_SCANNER.md), [rules](docs/SECURITY_RULES.md), [review](docs/SECURITY_REVIEW.md) and [tests](docs/SCANNER_TESTING.md). The managed launcher now starts the scanner. Manual setups also need a separate backend terminal running `.runtime/Scripts/python.exe -m app.scanner_worker`. The scanner inspects indicators in supported documents. It cannot establish that a file is safe to open.

## Local AI Workspace

Read [Phase 4](docs/PHASE_4.md), [Ollama installation](docs/LLM_SETUP.md), [manual testing](docs/AI_WORKSPACE.md) and [evaluation results](docs/AI_EVALUATION.md). This workstation has the Python runtime, dependencies, model and database migration. For normal Git Bash startup run `./scripts/start-dev.sh`. Open [AI Assistant](http://localhost:5173/ai-workspace) and sign in. API docs are at [Swagger](http://127.0.0.1:8000/docs).

For an existing Phase 3 installation with PostgreSQL and the Python environment ready, use the following from the repository root. Stop development workers before isolated testing. The Windows backup is bound to your account.

```bash
(cd frontend && npm ci)
(cd backend && .runtime/Scripts/python.exe -m pip install -r requirements.lock)
(cd backend && .runtime/Scripts/python.exe -m app.commands.backup && .runtime/Scripts/python.exe -m alembic upgrade head && .runtime/Scripts/python.exe -m alembic check)
./scripts/start-dev.sh
./scripts/setup-llm.sh
./scripts/check-services.sh
# Stop project-managed services only
./scripts/stop-dev.sh
# Use a dedicated sieve_test database with pgvector, no competing test workers
(cd backend && .runtime/Scripts/python.exe -m pytest -q)
(cd backend && REAL_CHAT=1 .runtime/Scripts/python.exe -m pytest -s tests/test_chat.py::test_real)
(cd frontend && npm run build)
```

For Chrome tests start test_server.py, isolated_worker.py and isolated_memory_worker.py in separate backend terminals using the same runtime. Run `npm run dev -- --mode test --port 5174` and then `npm test` in frontend terminals. The AI spec requires Ollama. If the model is unavailable check the model tag and loopback service before retrying. Keep local credentials in .env.

## Local memory setup

See [Phase 3](docs/PHASE_3.md) for eligibility, deployment, verification and limitations. For a fresh installation use PostgreSQL 17 with the [vector extension](docs/VECTOR_DATABASE.md) and install the locked Python dependencies before upgrading the schema. Run `./scripts/setup-embeddings.sh` once to fetch or verify the pinned MiniLM model. On this configured workstation the model is already cached. Keep the database, uploads, .env and model cache private.

## Single-command startup in Git Bash

Run these from the project root on this configured Windows workspace.

```bash
./scripts/start-dev.sh
./scripts/check-services.sh
# At the end of development
./scripts/stop-dev.sh
```

Start checks PostgreSQL, Alembic, Vite and API availability and launches missing services including the document and embedding workers. Stop targets managed process IDs with matching creation times. Servers running before startup stay running. Set SIEVE_PYTHON, SIEVE_PG_CTL and SIEVE_PGDATA to override local executable or cluster paths. The scripts expect the existing local ports. Keep the .env and .local folders private.

For an upgrade, follow [the migration instructions](docs/DATABASE.md) before starting the new version. On this installation use the existing environment from backend with `.venv/Scripts/uv.exe pip install --python .runtime/Scripts/python.exe -r requirements.lock`. For a new runtime use pip as shown below. Use `npm ci` in frontend. Install Git for Windows and use Git Bash for the shell scripts.

[Phase 2 guide](docs/PHASE_2.md) · [Worker](docs/WORKER_SETUP.md) · [Versioning](docs/VERSIONING.md) · [Provenance](docs/PROVENANCE.md) · [Integrity](docs/INTEGRITY.md)

## This Windows workspace

Open [the application](http://localhost:5173) and create a regular account. The [API health check](http://127.0.0.1:8000/api/v1/health) and [Swagger](http://127.0.0.1:8000/docs) run separately. No administrator or demo credentials were installed in the application database.

This machine uses a local PostgreSQL 17 cluster on 127.0.0.1 port 55432 because Docker was unavailable. The generated .env and .local folder are specific to this machine. Keep them private. To restart stopped services, run these commands from the project root in PowerShell. Skip services already running.

```powershell
# Database
& .local/node_modules/@embedded-postgres/windows-x64/native/bin/pg_ctl.exe -D .local/data -l .local/pg.log -o "-p 55432 -h 127.0.0.1" start

# API in its own terminal
Set-Location backend
.runtime/Scripts/python -m alembic upgrade head
.runtime/Scripts/python -m uvicorn app.main:app --port 8000 --no-proxy-headers --no-access-log

# Worker in another terminal from backend
.runtime/Scripts/python -m app.worker

# Embedding worker in a separate backend terminal
.runtime/Scripts/python -m app.memory_worker

# Web in another terminal from the root
Set-Location frontend
npm run dev
```

Stop the foreground servers with Ctrl+C. To stop the local cluster cleanly from the root use `& .local/node_modules/@embedded-postgres/windows-x64/native/bin/pg_ctl.exe -D .local/data stop -m fast`. Do not start Compose on the same port. Compose creates a separate data volume.

## New installation

Use Python 3.13, Node 22.12+ or 24, npm, Git and Docker Compose. Run from a fresh checkout. Start with an empty, private storage directory outside any public web root. Avoid synced folders for databases and private files. The script below refuses to replace an existing .env.

```powershell
python -c "from pathlib import Path; import secrets; f=Path('.env').open('x'); f.write(Path('.env.example').read_text().replace('replace_with_random_hex',secrets.token_hex(32),1).replace('replace_with_random_hex',secrets.token_hex(48))); f.close()"
docker compose up -d --wait
Set-Location backend
python -m venv .runtime
.runtime/Scripts/python -m pip install -r requirements.lock
.runtime/Scripts/python -m alembic upgrade head
.runtime/Scripts/python -m uvicorn app.main:app --port 8000 --no-proxy-headers --no-access-log
```

Run `.runtime/Scripts/python -m app.worker` and `.runtime/Scripts/python -m app.memory_worker` in separate backend terminals. From the root run `Set-Location frontend`, `npm ci` and `npm run dev`. On POSIX substitute .runtime/bin/python for .runtime/Scripts/python. Use the exact browser origin http://localhost:5173. The web server proxies /api to the backend.

## Administrator

From backend run `.runtime/Scripts/python -m app.admin`. Supply a new email and a unique password of 10–128 characters at the hidden prompt. Existing accounts cannot be overwritten. An administrator can manage other accounts through User Management. Public registration only creates regular users. Changing access invalidates the affected user's sessions. Administrators can view all users' documents and source metadata.

## Tests

Tests append generated records in a dedicated database ending in _test. Never use real records there. The current machine already has sieve_test. On Compose run `docker compose exec postgres createdb -U sieve sieve_test` once. If using an external database set TEST_DATABASE_URL explicitly.

1. In backend run `.runtime/Scripts/python -m pytest -q`, with the isolated worker stopped. Then run `.runtime/Scripts/python test_server.py` for the test API on port 8001 and start `.runtime/Scripts/python isolated_worker.py` and `.runtime/Scripts/python isolated_memory_worker.py` in separate backend terminals for Playwright.
2. In frontend run `npm run dev -- --mode test --port 5174`.
3. In another frontend terminal run `npm test` with Google Chrome installed. Set TEST_PYTHON to the absolute backend virtual environment interpreter if needed. Test screenshots are written under .local. Run `npm run build` for TypeScript and Vite.
4. Run `.runtime/Scripts/python -m alembic check` in backend to detect schema drift.

## Troubleshooting

If startup reports migration drift, inspect `python -m alembic current` in the configured backend environment and follow the upgrade instructions. If uploads remain queued, inspect Processing Queue for held jobs and check .local/worker-dev.log. A failed integrity check requires investigation before reuse. Check configured private storage, free disk space and read permissions. Never replace a baseline to silence a warning. For a port conflict, identify the project service using that port before restarting anything.

## Deployment boundaries

This is a development foundation. Serve the built frontend and proxy /api on one HTTPS origin in production. Configure ORIGIN and API_ORIGIN, set SECURE_COOKIES=true, protect Swagger, keep secrets outside source control and use a least-privileged database role. The development limiter is per process. Add shared throttling, external request size limits, monitoring, protected backups and parser isolation before accepting public traffic. Uploads receive format checks before asynchronous extraction and inspection. Treat downloaded content as untrusted.

[Architecture](docs/ARCHITECTURE.md) · [Database](docs/DATABASE.md) · [API](docs/API.md) · [Roadmap](docs/ROADMAP.md)

## Phase 7 · Local dependency analysis

Open [Memory Dependencies](http://localhost:5173/memory-dependencies) after sign-in. See the [migration, rollout limits and delivery inventory](docs/PHASE_7.md), [graph controls](docs/DEPENDENCY_GRAPH.md) and [measurements](docs/DEPENDENCY_EVALUATION.md). The existing Phase 6 restrictions remain in effect. No new packages are needed.
