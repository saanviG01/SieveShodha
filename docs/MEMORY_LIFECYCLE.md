# Memory lifecycle

Only the latest document revision qualifies. Uploading a replacement immediately supersedes earlier entries, even before approval. Restoration produces another pending revision. Reprocessing the same version invalidates earlier extraction IDs for retrieval. A failed re-embedding leaves previously committed generations in place.

The eligibility service checks owner activity, current version, completed processing, active nonempty extraction and recorded chunk count, both review states, integrity status, private file presence and SHA-256, and optionally the owner's verified source. The worker also compares each slice with the normalized extraction and chunk digest. The server repeats eligibility checks before queueing, in the worker, before publication and in retrieval. Only administrators can review. Approval does not change Not Scanned.

Queued, processing, failed and cancelled describe jobs. Published entries start Active. Deactivation changes Active to Inactive. Activation from Inactive or Blocked requires fresh eligibility and a published vector. Rejection blocks active entries. After renewed approval, explicitly activate blocked entries. Missing or changed files and disabled accounts fail closed at read time. A recorded integrity block is sticky. Use an independently verified new revision. Archive is terminal. Document deletion cascades to memory text, generations, jobs, events and result references. General audit rows and request metadata follow their own retention rules.

The library is an authorized management view including historical and blocked material. Search is the ordinary retrieval boundary. Link Phase 4 to that boundary only.
