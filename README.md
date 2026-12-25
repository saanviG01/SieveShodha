# <img src="frontend/public/mark.svg" alt="" width="32"> SieveShodha

SieveShodha is a document workspace for tracking where files came from, who reviewed them, and when their metadata changed. It is the first phase of a project to secure and recover AI memory.

[Quick start](#quick-start) · [Architecture](docs/ARCHITECTURE.md) · [API](docs/API.md) · [Database](docs/DATABASE.md) · [Testing](#testing) · [Roadmap](docs/ROADMAP.md)

> **Phase 1 uses manual review.** An administrator can approve a document while its scan status remains `Not Scanned`. Upload checks validate file structure only. AI retrieval, security scanning, quarantine, and recovery are planned features. No model or API key is required.

## What you can do

- **Manage documents.** Upload PDF, DOCX, or UTF-8 TXT files individually or in batches. Search by title or filename, filter by source or status, and switch between list and grid views.
- **Track sources.** Link a document to a source owned by the same account. Administrators can verify a source with notes. Editing the source clears its verification.
- **Review changes.** Administrators can record a decision and comments. Saving document metadata returns the document to `Pending` and preserves previous reviews.
- **Follow activity.** Check upload trends, storage usage, and notifications. Filter audit events and export matching records as CSV.

Regular users manage their own documents and sources. Administrators can access all users' documents and sources, manage accounts, and configure registration, allowed file types, and upload limits. The default limit is **10 MiB per file**.

## Quick start

Use Git, Python 3.13, Node.js 22.12+ or 24, npm, and Docker Compose with a running Docker engine. Compose runs PostgreSQL 17. The API and web app run on your host.

### 1. Prepare the database

```sh
git clone https://github.com/saanviG01/SieveShodha.git
cd SieveShodha
```

Run the following once from the repository root. It generates separate random values for the database password and JWT secret and refuses to overwrite an existing `.env`. If you already have a configured `.env`, skip this command.

```sh
node -e "const fs = require('fs'), env = fs.readFileSync('.env.example', 'utf8'); fs.writeFileSync('.env', env.replaceAll('replace_with_random_hex', () => require('crypto').randomBytes(32).toString('hex')), { flag: 'wx' })"
```

If port 5432 is busy, set `POSTGRES_PORT` in `.env` before starting Compose. If your checkout is in a synced folder, set `UPLOAD_DIR` to a private, unsynced directory before starting the API.

```sh
docker compose up -d --wait postgres
```

### 2. Start the API

In the same terminal, create the virtual environment and activate it for your shell. Use `python3` in place of `python` if needed to create the environment.

```sh
cd backend
python -m venv .runtime
```

| Shell | Activation command from `backend/` |
| --- | --- |
| PowerShell | `.\.runtime\Scripts\Activate.ps1` |
| Command Prompt | `.runtime\Scripts\activate.bat` |
| Bash or Zsh on macOS/Linux | `source .runtime/bin/activate` |

```sh
python -m pip install -r requirements.lock
python -m alembic upgrade head
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

Open the [health endpoint](http://127.0.0.1:8000/api/v1/health). The expected response is `{"api":true,"database":true,"storage":true}`. Explore the routes in [Swagger UI](http://127.0.0.1:8000/docs).

### 3. Start the web app

Open a second terminal at the repository root.

```sh
cd frontend
npm ci
npm run dev
```

Open [http://localhost:5173](http://localhost:5173). Use this exact origin with the default settings. Vite forwards `/api` requests to FastAPI on port 8000.

**Try the workflow.** Create an account and sign in. Under **Knowledge Sources**, create a source called *Research archive*. In **Upload Document**, select that source and upload a small text file. Open it under **Documents** to see its source, pending review, and activity history.

Stop the API and web app with Ctrl+C. Run `docker compose stop postgres` from the root to stop PostgreSQL while keeping its data. For subsequent starts, reuse your `.env` and virtual environment, start Compose, apply any new migrations, and restart both servers.

### Create an administrator

Registration creates regular accounts. To create the first administrator, open another terminal in `backend/`, activate the virtual environment, and run the following command.

```sh
python -m app.admin
```

Enter a full name, an unused email address, and a password of 10–128 characters. The command will not overwrite an existing account. Sign in as the administrator to review the uploaded file or change another account's access under **User Management**. Changing access revokes that account's sessions.

## How it works

```mermaid
flowchart TD
    UI["React 19 + TypeScript"] -->|"/api/v1"| Proxy["Vite dev server"]
    Proxy -->|"HTTP on port 8000"| API["FastAPI"]
    API -->|"SQLAlchemy + psycopg"| DB[("PostgreSQL 17")]
    API -->|"File reads and writes"| Files["Private upload directory"]
```

The [web client](frontend/src/shared.tsx) uses TanStack Query and Axios. The [API](backend/app/main.py) checks the request origin and requires `X-Sieve: 1` for writes. [Authentication](backend/app/auth.py) uses Argon2 password hashes, HTTP-only cookies, and revocable sessions.

PostgreSQL stores users, sessions, sources, document metadata, reviews, and audit events. The [document service](backend/app/library.py) associates each document record with a [local file](backend/app/storage.py) named by document UUID. **Back up PostgreSQL and the upload directory together.** The Compose volume contains the database only.

## Configuration

The backend loads `.env` from the repository root. [`.env.example`](.env.example) contains the local defaults. Existing environment variables take precedence. Keep secrets and uploads out of version control.

| Variable | Local setting or behavior |
| --- | --- |
| `POSTGRES_PASSWORD` | Generated for the Compose database user `sieve`. |
| `POSTGRES_PORT` | Defaults to `5432` on `127.0.0.1`. |
| `DATABASE_URL` | Optional `postgresql+psycopg://` URL. Overrides the backend's Compose connection settings. |
| `JWT_SECRET` | Required. Use a random secret of at least 32 characters. |
| `ORIGIN` / `API_ORIGIN` | Default browser origins are `http://localhost:5173` and `http://127.0.0.1:8000`, respectively. |
| `SECURE_COOKIES` | The example sets `false` for local HTTP. Use `true` with HTTPS. |
| `UPLOAD_DIR` | Defaults to `storage/uploads/` at the repository root. Use an absolute path for an override. |
| `TEST_DATABASE_URL` | Optional separate test connection. The database name must end in `_test`. |

## Testing

Tests apply migrations and leave generated records behind. Use a dedicated database with no real data. With Compose running, create the test database **once** from the repository root.

```sh
docker compose exec postgres createdb -U sieve sieve_test
```

For an external PostgreSQL instance, set `TEST_DATABASE_URL` explicitly. The test runner does not inherit `DATABASE_URL` as its test connection.

### API and build checks

| Working directory | Command | Purpose |
| --- | --- | --- |
| `backend/` with the environment active | `python -m pytest -q` | Run the [API tests](backend/tests/test_api.py) against the test database. |
| `backend/` with the environment active | `python -m alembic check` | Compare models with the migrated development database. |
| `frontend/` | `npm run build` | Type-check the app and build static assets in `frontend/dist/`. |

### Browser tests

Install Google Chrome. The [Playwright suite](frontend/tests/workspace.spec.ts) covers the document lifecycle, responsive layouts, administrator review, and account management. Start the following in separate terminals, leaving the first two running.

| Terminal | Working directory | Command |
| --- | --- | --- |
| 1 | `backend/` with the environment active | `python test_server.py` |
| 2 | `frontend/` | `npm run dev -- --mode test --port 5174` |
| 3 | `frontend/` | `npm test` |

The test UI on port 5174 proxies to the test API on port 8001. The administrator fixture defaults to `backend/.runtime/Scripts/python.exe`. On macOS/Linux run `TEST_PYTHON="$(pwd)/../backend/.runtime/bin/python" npm test` in terminal 3. For other environments, set `TEST_PYTHON` to the absolute interpreter path. Test uploads and workspace screenshots go under `.local/`.

## Before deployment

This setup targets local development. Before accepting public traffic, serve the built frontend and reverse-proxy `/api` on one HTTPS origin, configure both origins and secure cookies, restrict API documentation, and use a least-privileged database role. Add shared rate limiting, request size limits, isolated file parsing, monitoring, and tested backups. The current authentication limiter runs per process.

See the [architecture notes](docs/ARCHITECTURE.md) for storage failure modes and the [roadmap](docs/ROADMAP.md) for the proposed extraction and versioning work.
