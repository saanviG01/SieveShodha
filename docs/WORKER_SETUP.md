# Local worker

Start all local services from Git Bash with `./scripts/start-dev.sh`. For a foreground worker run the following from the project root.

```bash
cd backend
.runtime/Scripts/python.exe -m app.worker
```

Use the same environment, database and private storage as the API. Use `isolated_worker.py` only for browser tests. Redis and Docker were unavailable on the local PATH. PostgreSQL stores jobs, stages and leases. The parser is separate from queue claiming and publication.

The worker polls every two seconds while idle. An advisory transaction lock serializes capacity checks, then FOR UPDATE SKIP LOCKED claims eligible work. A unique partial index allows one active job per version. The default is one concurrent parser with a configurable maximum of four. Parser RSS is sampled against 768 MiB and the default timeout is 120 seconds. The child receives input through stdin. Cancellation is checked between stages and on heartbeat, approximately every two seconds.

A lease stale for 45 seconds is recovered on the next claim. Transient failures retry after exponential delays with two retries by default. Permanent parser errors need intervention. Manual retry creates a new job with current settings. Publication verifies the lease and swaps active content in the same transaction as inserts, status changes and notifications. Stale results cannot replace newer work.

Inspect Processing Queue and its job details for errors, heartbeat, stages, attempts and timestamps. Run `./scripts/check-services.sh` for local readiness. Managed process logs live in .local. A process check alone cannot guarantee successful parsing. If work stays queued, check automatic processing, storage access, worker configuration and database connectivity.

