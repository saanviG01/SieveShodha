# Phase 6 | Memory Firewall

The firewall extends the existing authenticated pipeline. Memory admission and publication use the recorded requester and maintenance operation. Search filters candidates before ranking. Evidence resolution rechecks the conversation binding through inference, publication and historical access. The existing security scanner, audit service and notification preferences remain authoritative.

## Local verification and rollout decision

Development is in Monitor at revision 1. No assignments or allow policies were activated for real users. Both development and isolated Alembic checks found no drift at 6dac0226f101. The Windows account-bound database exports in .local were verified as backup-20270101-130250.dpapi and backup-20270101-132023.dpapi. Counts for users, documents, versions, memories, embedding versions and responses matched before and after migration. These checks did not compare all rows byte for byte. Original files were not part of these backups.

Readiness found one unclassified current document, two active accounts without an assigned purpose, one scanner result needing attention and zero mandatory scanner holds. Nine purposes are enabled. There are no observed retrieval checks for estimating the effect of enforcement on development data. Enabling Enforce now would withhold protected operations. Phase 7 should wait for policy configuration, broader verification and review of the limitations below.

## Delivery and file inventory

The Memory Firewall runs locally inside existing services. No packages, external policy services or new environment variables are required. Both the protected development backup and the SQL schema must be kept with separately protected file storage. Never move private data into a test database.

|Area|Files changed for Phase 6|
|---|---|
|New backend|app/firewall.py, app/firewall_db.py, app/services/firewall.py, app/commands/check_firewall.py, app/commands/firewall_readiness.py, tests/test_firewall.py|
|Existing backend|app/main.py, app/auth.py, app/db.py, app/chat.py, app/chat_db.py, app/memories.py, app/memory_worker.py, app/commands/dev.py, app/services/memory.py, app/services/retrieval.py, app/services/rag.py, app/services/security/eligibility.py|
|Migration files|migrations/env.py, migrations/versions/6dac0226f100_firewall.py and 6dac0226f101_firewall_history.py|
|New frontend|src/pages/Firewall.tsx, src/firewall.css, tests/firewall.spec.ts|
|Existing frontend|src/main.tsx, src/shared.tsx, src/pages/AI.tsx, src/pages/Library.tsx, src/pages/Memory.tsx, tests/workspace.spec.ts|
|Documentation|This handoff, the linked firewall guides, README, API, architecture, database, roadmap, AI workspace and scanner guides|

The frontend replaces the placeholder with nine tabs. Administration is limited to existing administrators. Members can select eligible purposes and see their own activity, requests, grants and authorized documents. The dashboard uses logged operations, not distinct users or searches. Metadata views and rechecks may generate multiple decisions for one interaction.

## Installation and routine startup

This development database has already been upgraded. For another Phase 5 installation, stop application writers, keep PostgreSQL available, back up private files and run these Git Bash commands.

```bash
cd ~/OneDrive/Desktop/SieveShodha/backend
py=.runtime/Scripts/python.exe
"$py" isolated_migration.py upgrade head && "$py" isolated_migration.py check
"$py" -m app.commands.backup && "$py" -m alembic upgrade head && "$py" -m alembic check
```

Normal Git Bash commands from the project root follow.

```bash
cd ~/OneDrive/Desktop/SieveShodha
./scripts/start-dev.sh
./scripts/check-services.sh
(cd backend && .runtime/Scripts/python.exe -m app.commands.check_firewall)
(cd backend && .runtime/Scripts/python.exe -m app.commands.firewall_readiness)
# When finished
./scripts/stop-dev.sh
```

Open [Memory Firewall](http://localhost:5173/memory-firewall), [API health](http://127.0.0.1:8000/api/v1/health) or [OpenAPI](http://127.0.0.1:8000/docs). PostgreSQL uses loopback port 55432. The browser test API uses 8001 and the test frontend uses 5174.

## Operational guides

- [Architecture, mode and enforcement](MEMORY_FIREWALL.md)
- [Policies and templates](FIREWALL_POLICIES.md)
- [Purposes and chats](PURPOSE_ACCESS_CONTROL.md)
- [Classification history](DATA_CLASSIFICATION.md)
- [Requests and grant lifecycle](ACCESS_REQUESTS.md)
- [Simulation](FIREWALL_SIMULATION.md)
- [Manual verification, truth table and automated commands](FIREWALL_TESTING.md)
- [Measurements and test record](FIREWALL_EVALUATION.md)
- [API](API.md) and [database inspection](DATABASE.md)

## Rollout limits

The default is Monitor with no allow policies or interactive assignments. Do not enable enforcement until administrators have reviewed scan holds, classified documents, assigned purposes, created worker and interactive policies, simulated relevant paths and verified ordinary and revoked access. Existing chats without purpose cannot automatically qualify under enforcement. No deployment or Phase 7 work is included.

The small local installation is the design target. Large collections may make scanning, repeated historical rechecks and readiness slow. Policy, grant, assignment and classification lists use browser pagination. Decision history uses server-side pagination. The builder offers a fixed selector model. It does not implement arbitrary nested logic, per-memory overrides, hypothetical scanner findings, or automated proof that all policy combinations are reachable. Readiness uses observed retrieval checks and aggregate risk counts. It cannot predict every affected conversation. Audit records do not capture free-text reasons for every administrative toggle. Cached pages and already exported content cannot provide instant revocation. No multi-process stress, disaster recovery or live rollback exercise has been certified.
