# Local verification

Use only synthetic data in the isolated database. Stop competing isolated services. The existing test helpers check the database name suffix. From Git Bash run the following commands in sequence.

```bash
cd ~/OneDrive/Desktop/SieveShodha/backend
py=.runtime/Scripts/python.exe
"$py" isolated_migration.py upgrade head
"$py" isolated_migration.py check
"$py" -m pytest -q -s tests/test_firewall.py
REAL_CHAT=1 "$py" -m pytest -q
"$py" isolated_browser.py firewall.spec.ts
"$py" isolated_browser.py
(cd ../frontend && npm run build)
```

Real-model cases require the local model and the Chrome tests require installed Chrome. Run the normal development launcher first to provide local Ollama. Never run the isolated workers in parallel with pytest. The browser launcher drains queued synthetic jobs before and after the suite.

## Truth table

Each row assumes that the earlier gates pass unless stated otherwise. These rows refer to retrieval, not to administrative document inspection.

|Condition|Evaluated|Monitor|Enforce|
|---|---|---|---|
|Invalid session or foreign private resource|Refused before evaluation|Refused|Refused|
|Emergency, integrity failure, superseded version, mandatory scanner hold or unapproved document|Deny|Deny|Deny|
|Revoked, expired or invalid selected purpose|Deny or request rejected|Blocked|Blocked|
|No purpose, no allow or matching explicit deny|Deny|Existing access|Deny|
|Applicable allow with missing label or invalid snapshot|Indeterminate|Existing access|Blocked|
|Confidential with a generic allow only|Deny|Existing access|Deny|
|Grantable review plus allow, no grant|Review required|Existing access|Blocked|
|All reviews satisfied, applicable allow, no other restriction|Allow|Allow|Allow|
|Grant expired, revoked, wrong operation, different subject, version or policy|Review still required|Existing access|Blocked|
|Required checks complete and explicit allow only|Allow|Allow|Allow|

## Manual walkthrough

1. Use an isolated administrator and a separate synthetic member. Upload a text file containing “The test library opens at nine on weekdays.” Wait for processing. Review scanner coverage, address any mandatory hold and approve the current version.
2. In Classifications label that version Internal with a reason. In Purposes assign General Assistance to the member. In Policies create a maintenance allow using the Maintenance template, target the version and choose Knowledge Maintenance. Publish after preview.
3. Create an interactive allow for the same version, member and General Assistance. Select view, graph, search, retrieval, context, AI generation, publication, history, citation, evidence and the desired export operations. Preview, simulate, and publish.
4. Generate memory. As the member select the purpose and search for “library” with keyword, semantic and hybrid modes. Open Memory Explorer. In a new chat select the same purpose, ask when the library opens and inspect citations and the firewall reference.
5. Publish a grantable review for MEMORY_SEARCH with matching scope. Observe separate evaluated and enforced outcomes in Monitor. In isolated Settings review readiness and confirm Enforce. Search must be empty until the member requests access and the other administrator approves. Revoke the grant, then check search and history again.
6. Simulate an overlapping deny, then publish it. Verify a higher-priority allow cannot override it. Restore an earlier rule as a new version. Check that historical versions remain intact.
7. Activate a one-hour retrieval pause with a synthetic reason. Confirm search is unavailable, settings are reachable and release restores otherwise permitted retrieval. Reclassify Confidential and remove the assignment. Reopen the earlier answer and export. No dependent answer or citation should be disclosed.
8. Return the isolated environment to its prior configuration and review audit events. Do not apply test policies or Enforce to personal development data.

If the UI reports a stale revision, reload and review the changed policy before publishing. Check both scanner and firewall modes. Unclassified documents, missing worker permissions and expired purposes can independently withhold knowledge. Inspect the worker and scanner logs under .local if jobs stop progressing.
