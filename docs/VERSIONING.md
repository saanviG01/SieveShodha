# Version history

A document owns numbered revisions. A row lock serializes uploads and restoration. The highest number is current. A unique database constraint prevents duplicate numbers. The logical document mirrors current file attributes for Phase 1 compatibility. New revisions have fresh private storage keys and begin Pending, Not Scanned and Queued. Manual review targets a version. Historical downloads remain access-controlled.

An exact-byte duplicate returns HTTP 409 with the matching document only within the same owner scope. Confirm policy permits explicit resubmission with confirm=true. Block policy refuses the copy. Normalized equality is checked after processing without similarity scores.

The comparison page accepts two versions of one document. Python difflib compares normalized lines in side-by-side or unified form. It caps inputs at 300,000 characters and 6,000 lines per revision. Metadata and source snapshots are shown alongside the text. A difference alone establishes no risk.

Restoration rechecks the baseline, copies the historical bytes to a fresh key, preserves the source snapshot and records the restoring actor plus the original version ID. It never rewinds the counter. Deleting a document deletes all its versions and processing rows and attempts to remove all their files. Audit events survive.

