# Operator reconciliation

From backend run the following under the local database operator account.

```bash
py=.runtime/Scripts/python.exe
"$py" -m app.commands.check_dependencies
"$py" -m app.commands.reconcile_dependencies --dry-run
# Only after reviewing proposed index work and verifying a backup
"$py" -m app.commands.reconcile_dependencies --apply
"$py" -m app.commands.reconcile_dependencies --dry-run
```

The graph has no derived edge table. Existing foreign keys and historical manifests are always authoritative. PostgreSQL maintains the expression index over the original generation reference. The operator checks validity and reports memory to extraction mismatches and unresolved historical links in UUID pages of 500. Unresolved history can be intentional. Counts contain no resource names. The command does not repair missing records, rewrite evidence or infer quotations.

Apply serializes cooperating operators with an advisory lock. Only a missing or invalid ix_dep_generation is created or rebuilt. A conflicting definition requires operator review. Existing valid indexes require zero updates. Rebuilding takes a table lock. Use a maintenance window. Lock waits are limited to three seconds and statements to thirty. Interruption before commit rolls back the transaction. Rerun from the start after checking the cause. Audit entries identify reconciliation work. Authorization here is local database access and DDL privileges, not an HTTP endpoint.
