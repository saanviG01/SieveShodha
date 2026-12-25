# SieveShodha

AI Memory Security and Recovery Platform · Phase 1

Manage private documents, track source provenance and review activity. The dashboard reads PostgreSQL. There are no AI calls, malware scans, risk scores or trust predictions. Review decisions and source verification are manual.

## This Windows workspace

Open [the application](http://localhost:5173) and create a regular account. The [API health check](http://127.0.0.1:8000/api/v1/health) and [Swagger](http://127.0.0.1:8000/docs) run separately. No administrator or demo credentials were installed in the application database.

This machine uses a local PostgreSQL 17 cluster on 127.0.0.1 port 55432 because Docker was unavailable. The generated .env and .local folder are specific to this machine. Keep them private. To restart stopped services, run these commands from the project root in PowerShell. Skip services already running.

```powershell
# Database
& .local/node_modules/@embedded-postgres/windows-x64/native/bin/pg_ctl.exe -D .local/data -l .local/pg.log -o "-p 55432 -h 127.0.0.1" start

# API in its own terminal
Set-Location backend
.runtime/Scripts/python -m alembic upgrade head
.runtime/Scripts/python -m uvicorn app.main:app --port 8000 --no-proxy-headers

# Web in a second terminal from the root
Set-Location frontend
npm run dev
```

Stop the two foreground servers with Ctrl+C. To stop the local cluster cleanly from the root use `& .local/node_modules/@embedded-postgres/windows-x64/native/bin/pg_ctl.exe -D .local/data stop -m fast`. Do not start Compose on the same port. Compose creates a separate data volume.

## New installation

Use Python 3.13, Node 22.12+ or 24, npm, Git and Docker Compose. Run from a fresh checkout. Start with an empty, private storage directory outside any public web root. Avoid synced folders for databases and private files. The script below refuses to replace an existing .env.

```powershell
python -c "from pathlib import Path; import secrets; f=Path('.env').open('x'); f.write(Path('.env.example').read_text().replace('replace_with_random_hex',secrets.token_hex(32),1).replace('replace_with_random_hex',secrets.token_hex(48))); f.close()"
docker compose up -d --wait
Set-Location backend
python -m venv .runtime
.runtime/Scripts/python -m pip install -r requirements.lock
.runtime/Scripts/python -m alembic upgrade head
.runtime/Scripts/python -m uvicorn app.main:app --port 8000 --no-proxy-headers
```

In a second terminal from the root run `Set-Location frontend`, `npm ci` and `npm run dev`. On POSIX substitute .runtime/bin/python for .runtime/Scripts/python. Use the exact browser origin http://localhost:5173. The web server proxies /api to the backend.

## Administrator

From backend run `.runtime/Scripts/python -m app.admin`. Supply a new email and a unique password of 10–128 characters at the hidden prompt. Existing accounts cannot be overwritten. An administrator can manage other accounts through User Management. Public registration only creates regular users. Changing access invalidates the affected user's sessions. Administrators can view all users' documents and source metadata.

## Tests

Tests append generated records in a dedicated database ending in _test. Never use real records there. The current machine already has sieve_test. On Compose run `docker compose exec postgres createdb -U sieve sieve_test` once. If using an external database set TEST_DATABASE_URL explicitly.

1. In backend run `.runtime/Scripts/python -m pytest -q`, then `.runtime/Scripts/python test_server.py` for the test API on port 8001.
2. In frontend run `npm run dev -- --mode test --port 5174`.
3. In another frontend terminal run `npm test` with Google Chrome installed. Set TEST_PYTHON to the absolute backend virtual environment interpreter if needed. Test screenshots are written under .local. Run `npm run build` for TypeScript and Vite.
4. Run `.runtime/Scripts/python -m alembic check` in backend to detect schema drift.

## Deployment boundaries

This is a development foundation. Serve the built frontend and proxy /api on one HTTPS origin in production. Configure ORIGIN and API_ORIGIN, set SECURE_COOKIES=true, protect Swagger, keep secrets outside source control and use a least-privileged database role. The development limiter is per process. Add shared throttling, external request size limits, monitoring, protected backups and parser isolation before accepting public traffic. Files receive format checks only. Treat downloaded content as untrusted.

[Architecture](docs/ARCHITECTURE.md) · [Database](docs/DATABASE.md) · [API](docs/API.md) · [Roadmap](docs/ROADMAP.md)
