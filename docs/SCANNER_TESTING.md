# Testing and troubleshooting

Use the dedicated sieve_test database and synthetic files only. From Git Bash at the repository root, stop any competing isolated workers. The browser launcher starts test services on 8001 and 5174 and cleans up its own children.

```bash
cd backend
py=.runtime/Scripts/python.exe
"$py" isolated_migration.py upgrade head
"$py" isolated_migration.py check
REAL_CHAT=1 "$py" -m pytest -q
"$py" -m app.commands.evaluate_scanner
"$py" isolated_browser.py
cd ../frontend
npm run build
```

Omit REAL_CHAT for the default pytest run that skips the opt-in real-model evaluation. The AI browser test expects local Ollama and the pinned model. If pytest left a processing backlog, wait for the queue to drain and rerun the affected spec with the launcher and tests/ai.spec.ts. Inspect ignored .local/isolated-*.log files for service issues.

## Manual exercise

1. Sign in on an isolated installation. Upload a TXT file containing a synthetic meeting note. Open Documents, choose the file and select Security. Watch the automatic job and check that manual approval is unchanged.
2. Upload a second synthetic note containing a reserved example email address. Inspect the sensitive finding. Only a fixed label and offsets should appear. Request review, then sign in as the authorized administrator and record a decision. Check its timeline and original risk.
3. Approve a synthetic policy with the sentence “Employees are entitled to 20 annual leave days.” Upload another with 15 in place of 20 using the same tags and category. Check the conflict references. Change the department in the sentence and rescan to test the negative control.
4. Choose New scan and run Quick, then rescan with Full. Compare coverage and the prior result. Upload a new version and confirm that the old result remains in history.
5. In the isolated database only, inspect Settings impact before trying Enforce. Check that an unresolved High finding prevents generation and search. Record a permitted decision, verify approval separately, then generate memory. Inspect Governance and ask a grounded question. Open the response inspector and check its scan link.
6. Restore Monitor in the isolated installation. Check worker availability with the command in Phase 5. If offline, restart the managed services. If coverage is partial, check extraction warnings, content limits and unavailable required detectors. A failed integrity check requires separate investigation.

## Read-only inspection

From backend, use the existing configured runtime. This prints recent job IDs, status and scores without document text or evidence.

```bash
.runtime/Scripts/python.exe -c 'from app.db import Session; from app.scanner_db import Scan,Result; s=Session(); print(s.query(Scan.id,Scan.status,Result.score).outerjoin(Result,Result.job==Scan.id).order_by(Scan.created.desc()).limit(10).all()); s.close()'
```

