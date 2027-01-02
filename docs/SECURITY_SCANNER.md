# Local scanner workflow

Open Security Scanner in the sidebar. The overview uses the signed-in account's document access. Current job metrics use the latest job for each current target. Activity and recent jobs include history. Document counts exclude direct memory jobs. Awaiting completion counts documents without a completed latest job, including failures. A completed job can be outdated or have insufficient coverage for the current policy. Open a result to check the live decision.

## Requests

- Processing publishes its extraction and a scan job in one transaction when automatic scanning is on. Linked source verification changes can request a new job. Original document approval is separate.
- New scan accepts supported versions, including historical versions. Quick covers integrity, source, instruction, identifier, credential, exact duplicate and policy checks. Full includes enabled checks. Targeted uses an explicit selection. Administrators can choose up to 25 targets. Use a memory's Governance section to inspect a specific entry.
- An equivalent pending or completed request reuses its job. Use Rescan to repeat it deliberately. Retry a failed, cancelled or partial attempt from its detail page. A result can be compared with its predecessor. Unchecked findings are listed separately.
- Progress is based on detector stages, including skips. The worker uses a PostgreSQL claim lock, row locks, a unique active target index and 40-second renewable leases. A child process performs bounded work. The supervisor enforces concurrency and timeout limits and recovers expired attempts. Stale leases cannot publish. Claims and results use separate transactions. A crash can delay recovery until lease expiration.

## Freshness and eligibility

The input signature binds the target, expected file digest, extraction identity and hashes, source state, category, tags, integrity and bounded peer dataset. Detector configuration and inspection settings have a separate revision. A worker checks the file before and after scanning. On publication it rechecks the inputs, current version and lease. An obsolete attempt becomes Superseded. A new version never inherits the original scan. Reprocessing and source changes can invalidate related scans. Rule changes invalidate existing results without silently launching a full backfill.

Monitor is the initial mode. The existing manual approval, active owner, file integrity and source requirements remain independent. Memory eligibility rehashes the live file. Scanner status alone is not a live file check. Enforce additionally requires the latest job to be fresh and complete, all required runs to be complete, and no unresolved findings at or above the configured severity. Restricted categories and required source verification cannot be waived. A requested direct scan on an active memory can hold the entire version. A direct scan is optional until requested.

Preview impact in Settings. Save changed requirements in Monitor, backfill and review, then inspect the saved-policy preview before switching to Enforce. Quick or Targeted as the latest job can hold a previously eligible version. Run Full to restore required coverage. Retained memories and embeddings remain available for authorized governance. Search, generation, model-context admission, publication, historical evidence and chat exports use the common memory policy. A browser already displaying evidence can retain it until its next refresh.


## Phase 6

The [Memory Firewall](MEMORY_FIREWALL.md) reads the scanner eligibility service and unresolved severity counts. Mandatory scanner restrictions continue to hold in firewall Monitor. Optional firewall rules can additionally require completed fresh checks or a specific severity threshold. The scanner configuration is not changed by migration.

## Dependency inspection

Open View finding dependencies for the version and scan. Enable related knowledge for recorded offset overlaps or scanner peer candidates. Analyze version usage opens the wider version scope. [Graph access](DEPENDENCY_AUTHORIZATION.md) still requires firewall permission. A finding does not automatically implicate all associated segments.
