# Synthetic verification

Run from backend in Git Bash. Start the normal local app first for local Ollama. Use a dedicated sieve_test database with pgvector. Never copy development data. Run these commands sequentially to avoid competing isolated workers.

```bash
py=.runtime/Scripts/python.exe
"$py" isolated_migration.py upgrade head
"$py" isolated_migration.py check
"$py" -m pytest -q -s tests/test_dependencies.py tests/test_dependency_history.py
REAL_CHAT=1 "$py" -m pytest -q
"$py" benchmark_dependencies.py
"$py" isolated_browser.py dependencies.spec.ts
"$py" isolated_browser.py
(cd ../frontend && npm run build)
```

1. In the isolated app sign in as a synthetic member. Create a university source, upload a short library policy, finish extraction and review the scan. Have an isolated reviewer approve it. Generate memories and wait for embedding publication.
2. Open the document version and choose Analyze impact. Check chunk and memory identities. Search for library hours. Confirm the ranked request under RETURNED_IN.
3. Ask a scoped question. Inspect a published quotation. Trace its response back to the generation and source. Verify an unrelated account cannot open the response.
4. In Path finder choose the document and response. Compare the graph highlight to the ordered list. Narrow the hop count to observe incomplete coverage. Test JSON and CSV after approval.
5. Compare current with hypothetical retirement. Reopen the document and confirm no version changed. Add a second version and check that old lineage still uses its original extraction. Restore only in the synthetic versioning workflow.
6. Use [the isolated firewall walkthrough](FIREWALL_TESTING.md) to check denial, expiry and grant revocation. Queue a check and reopen it under the intended purpose. Verify no stale result is returned.
7. Check the synthetic scanner fixture in the tests. Enable related knowledge for location overlap. Verify no raw indicators are present. Run the reconciliation test only on sieve_test. It exercises transactional index removal and repair inside an outer rollback.

If jobs remain pending, inspect the isolated worker logs and ensure no other test processes are consuming jobs. Check classification, purpose, scan freshness, document review and active generation before diagnosing missing paths. An accessible graph can still fail export when export rules are stricter.
