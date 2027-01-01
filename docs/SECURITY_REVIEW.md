# Review findings

Open Findings, choose a row and check the document, version, rule revision, masked indicator and location. Offsets count Unicode code points from zero and the end is exclusive. Direct memory offsets are relative to the segment. Follow the document link only if authorized to inspect the original.

A document owner can request Under Review on an Open finding. Administrators use the project's existing document review access and can reopen, confirm, mark False Positive, record Accepted Risk, or mark Resolved. The reason list is constrained to avoid collecting confidential text in comments. Use the appropriate reason and confirm. The timeline records reviewer, timestamp, reason, previous status, decision and evidence reference. No arbitrary reviewer IDs or free text are accepted.

Open, Under Review and Confirmed count as outstanding. False Positive, Accepted Risk and Resolved discharge that finding for that scan only. A rescan starts fresh. Reviews never override integrity, document ownership, approval, required provenance, category restrictions or coverage. Notifications respect user and scanner settings. Consult Audit Logs for the associated scanner events. Deleting a document removes dependent scan history under the existing document deletion model. Audit references remain.

