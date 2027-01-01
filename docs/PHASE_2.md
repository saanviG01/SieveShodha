# Phase 2 delivery

SieveShodha keeps Phase 1 authentication, authorization, source ownership, manual reviews, private files, settings and audit history. The existing React application uses the same API prefix and cookies. No models, embeddings, OCR or security analysis run.

## Workflow

1. Choose files and optional metadata on Upload Document. A successful upload commits a document, version, source snapshot and durable job. Closing the page after upload leaves the queue intact.
2. Inspect Processing Queue for stage changes, events and retry controls. If automatic processing is disabled, choose Start on the held job.
3. Open a version from Document Versions. Read the extracted text, search, inspect chunk offsets, compare metadata and trace source records. A warning about missing text may mean a PDF needs OCR.
4. Check file integrity separately. Review is independent. Upload revisions or restore old ones without replacing stored files.

## Operational limits

- Review status, scan status, source verification, integrity and processing are independent. Prior approvals stay on prior versions. Processing never approves content.
- Dashboard document states, word counts and chunks use current versions. Trend charts use the latest published result per current version in the selected period. Failure counts are jobs in the selected period. Storage is the sum of recorded retained file sizes, including restored copies. Missing files still have a recorded size.
- API upload validation reads a bounded file into memory. Database and filesystem commits are separate. Reconcile orphan files after a crash. Keep backups of both.
- The worker limits time and samples memory. A separate subprocess with a reduced environment is still running as the worker OS user. Use a dedicated restricted service account and an OS sandbox with no network for public deployments.
- Document history displays the latest 100 events. Results are retained internally across successful reprocessing. The reader selects the latest published extraction for each version. Comparisons have explicit size limits. Native browser policies may restrict multiple downloads.
- Long files, unusual encodings, DOCX text boxes, embedded objects, multi-column PDF layouts and malformed files can require manual inspection. The provenance diagram uses accessible React buttons and CSS with a list view.

See [processing](DOCUMENT_PROCESSING.md), [versioning](VERSIONING.md), [provenance](PROVENANCE.md), [integrity](INTEGRITY.md), [worker](WORKER_SETUP.md), [database](DATABASE.md) and [API](API.md).

