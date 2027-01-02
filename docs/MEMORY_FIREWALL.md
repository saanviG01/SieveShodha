# Memory Firewall

The FastAPI process and embedding worker call app.services.firewall. No network policy service, LLM or new worker is needed for authorization. The same PostgreSQL settings record is read with a shared lock for a batch and an exclusive lock for administrative changes. Configuration changes increment its revision. Each batch reloads active immutable definitions, assignments, label history, grants and emergency scopes. No permission result is cached across batches.

## Enforcement boundaries

* Authentication verifies the signed cookie, current login and active account. Existing owner and administrator checks still limit resource queries. A chat always belongs to its owner.
* Enqueue, embedding start, activation and publication check maintenance controls. A deterministic rejection at execution ends the job. Requeue after the relevant configuration or resource changes.
* Search intersects eligible version, content and memory type before keyword ranking, cosine distance or reciprocal rank fusion. It checks final results against the active generation. Read, graph, filters, comparisons and retrieval logs use operation-specific checks.
* Chat options, retrieval, evidence resolution, model dispatch, progress checks, publication and subsequent history reads re-evaluate access. If any dependency is unavailable the protected answer, evidence and validation are withheld together. Questions and titles remain personal data. Streaming emits progress, never provisional answer text.
* Documents and their original files retain the existing document management permissions. A firewall rule is not file encryption or an installation-wide document ACL.

## Modes and emergencies

Monitor is the migration default. A hypothetical denial may appear alongside an enforced allow. Existing retrieval restrictions still apply. Authorized legacy browsing can inspect inactive or superseded records in Monitor. Enforce requires positive authorization and rejects missing inputs. Scanner mode is independent. Emergency pauses apply in both modes to new generation, retrieval, responses, a source or a classification. An administrator supplies scope, reason and duration and can release early from Settings.

## Evidence and retention

Decision records group identical candidates by version and memory type within each operation. The correlation UUID links checks in the same session of database work. Administrative changes use the existing audit pipeline. Runtime decisions include policy-version matches and a safe control trace. They exclude prompts, answers, document text, tokens and full justification text. Database errors abort mandatory writes. The existing minute cleanup removes decisions beyond configured retention, marks expired requests and warns about short remaining grant lifetimes. Expiration itself uses server time on each authorization.

An already delivered answer, local copy or export cannot be recalled. A running inference may consume already authorized input before a later revocation is observed. The API withholds the subsequent answer when access changes. Use the [testing guide](FIREWALL_TESTING.md) before enabling Enforce.

## Dependency inspection

[Dependency authorization](DEPENDENCY_AUTHORIZATION.md) reuses the batch evaluator, scanner gates and original chat checks. The classifications view links to version impact. The proposed rule preview is limited to administrators, a saved revision and the viewer's current eligible graph scope. See [simulation limits](IMPACT_ANALYSIS.md).
