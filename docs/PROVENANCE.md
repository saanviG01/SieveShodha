# Provenance

Each document_versions.provenance JSONB snapshot stores the source record if one was linked, manual verifier and notes when present, capture time, title, category, tags and description. Source URLs are inert text. The snapshot is taken at upload or, for existing records, during backfill. A backfill snapshot describes what was available then. It cannot prove what the source looked like on the original upload date.

Editing a live source clears its verification and leaves snapshots unchanged. A new version captures the currently linked source. Restoring retains the earlier snapshot. Manual verification records a human decision about the source alone.

Provenance Explorer searches filenames, document titles and source snapshot names. Select a node or switch to List to inspect links from a source through a document, revision, extraction and normalized digest to the aggregate chunk count. The chunk list gives exact offsets, page or section ranges, heading context and a link into normalized text. Missing relationships are omitted.

