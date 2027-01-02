# API guide

[Swagger UI](http://127.0.0.1:8000/docs) and [OpenAPI JSON](http://127.0.0.1:8000/openapi.json) describe the schemas. The base is /api/v1. Send cookies and X-Sieve set to 1 on mutations, including registration and login. Browser requests must originate from the configured frontend or API origin. Strict same-site cookies, custom header checks and restricted CORS protect state changes. Do not use a wildcard origin. Keep cookie paths intact through the proxy.

| Group | Methods and paths |
|---|---|
| Authentication | POST /auth/register, /auth/login, /auth/logout, /auth/refresh, /auth/password. GET and PATCH /auth/me |
| Documents | GET and multipart POST /documents. GET, PATCH and DELETE /documents/{id}. GET /documents/{id}/download. Administrator POST /documents/{id}/review |
| Sources | GET and POST /sources. PATCH and DELETE /sources/{id}. Administrator POST /sources/{id}/verify |
| Dashboard | GET /dashboard?days=30. Period applies to charts and recent uploads. Totals and latest records cover all dates |
| Accounts | Administrator GET /users and PATCH /users/{id} |
| Activity | GET /audit-logs. Use export=true for all matching CSV rows |
| Settings | GET and PUT /settings. Administrator PUT /settings/application |
| Alerts | GET /notifications returns latest 30. POST /notifications/read marks all read |
| Availability | GET /health probes SQL, API and local storage access |

Upload one file under file, with optional title, category, description, tags and source UUID. The initial limit is 10 MiB per request file. Administrators can set 1–100 MiB. Document list parameters include q, kind, status, category, source, day, sort, asc and p. Audit filters include q, start, end, actor, action and p. Pagination starts at 1.

Errors return a detail field. A 401 may be retried once after refresh. A 403 indicates a permission or origin failure. Missing or out-of-scope resources return 404. Conflicts use 409, oversized files 413, unsupported formats 415, validation failures 422 and throttling 429.

## Processing API

All paths below follow /api/v1. Document access requires ownership or an administrator. Version lookup also checks its parent. Use the vid query parameter for a historical version on document subresources. Omit it for current content. Paginated lists use p starting at one, ten items per page, with items and total. Use the same session, X-Sieve header and configured origin as Phase 1.

| Method | Route |
|---|---|
| POST | /documents/duplicates/check with multipart file |
| GET | /documents/{id}/duplicates, /documents/{id}/metadata, /documents/{id}/processing-status |
| POST | /documents/{id}/process or /documents/{id}/reprocess |
| GET | /documents/{id}/processing-history |
| GET | /documents/{id}/content, /content/search, /content/download, /sections, /chunks, /chunks/{chunk_id} under the same document |
| GET | /versions and /documents/{id}/versions |
| POST | /documents/{id}/versions with multipart file, description, notes and optional confirm |
| GET | /documents/{id}/versions/{vid} and its /download, /content and /chunks |
| POST | /documents/{id}/versions/{vid}/restore |
| GET | /documents/{id}/versions/compare?left={first}&right={second} |
| GET | /documents/{id}/provenance and /documents/{id}/provenance/graph |
| GET | /documents/{id}/integrity and /documents/{id}/integrity/history |
| POST | /documents/{id}/integrity/verify |
| GET | /processing/jobs, /processing/jobs/{job}, /processing/jobs/{job}/events, /processing/statistics |
| POST | /processing/jobs/{job}/cancel or /processing/jobs/{job}/retry |
| GET | /dashboard/processing, /dashboard/versions, /dashboard/integrity return a shared aggregate with days from 1 to 90 |
| GET, PUT | /settings/processing requires an administrator. Upload formats and size remain under /settings/application |
| POST | /notifications/{id}/read |

Document filters add processing, integrity, multiple and duplicate. Versions accept q, by, day, integrity and asc. Jobs accept q, by, day, status, kind and asc. Content uses offset, raw, number for PDF page, q and zero-based match. Each response covers up to 10,000 code points. Chunks accept q and number.

Example from the authenticated frontend with the shared Axios client and an authorized document ID.

```ts
const { data } = await api.get("/documents/" + id + "/content", {
  params: { q: "reference", match: 0 }
})
await api.post("/documents/" + id + "/integrity/verify")
```

A search on empty published content returns this shape.

```json
{"text":"","start":0,"length":0,"matches":0,"hit":null,"page_end":0}
```

A missing extraction returns 409 with `{"detail":"No extraction available yet."}`. Duplicate responses use 409 with detail.message, detail.document and detail.allowed. Confirm policy accepts explicit confirm=true. Invalid inputs return 422, unsupported MIME 415, size limits 413, missing sessions 401, forbidden actions 403, inaccessible resources 404 and throttled work 429. No private storage key or lease is returned.

## Memory operations

The full parameter lists are in Swagger. The following routes use the existing authenticated /api/v1 prefix and X-Sieve header for mutations.

| Route | Purpose |
|---|---|
| GET /documents/{key}/memory-eligibility | Review eligibility, blockers and queue state |
| POST /documents/{key}/generate-memory | Enqueue an eligible version with optional chunk, kind and vid |
| GET /memories, /memories/{key}, /memories/{key}/versions | Authorized library, provenance and embedding history |
| POST /memories/{key}/{action} | Activate, deactivate, archive or re-embed |
| GET /memory-graph?key=... | Bounded neighborhood with optional relation and size |
| POST /memories/{key}/relationships/{other}?decision=Confirmed | Confirm or use Dismissed for a same-owner pair |
| GET /memory-timeline | Filter events by q, actor, document_id, source, start and end |
| POST /search/{mode} | Use semantic, hybrid or keyword with JSON such as `{"query":"library borrowing rules","top_k":5}` |
| GET /retrieval-logs and /retrieval-logs/export | Filter by mode, actor (admin), document_id, memory, start, end and sort (recent, slowest or fastest) |
| GET /retrieval-logs/{key}/results | Visible ranked references and scores |
| DELETE /search/history/{key} | Hide one of your own requests |
| GET /embedding-jobs | Job status and progress |
| GET /embeddings/models | Administrator model revision, count, latest generation and vector bytes |
| GET /dashboard/memory and /dashboard/memory-trends | Scoped statistics and UTC time series |

Invalid decisions return 422. A private or missing pair returns 404. Ineligible or incompatible pairs return 409. No decision modifies text, review, authority or ranking.

## Phase 4

All routes use /api/v1, the existing session cookies and X-Sieve header set to 1 for mutations. See /docs for typed inputs. Use the Vite proxy. Never send private questions as URL parameters.

- GET /chat/options returns eligible documents, sources and preferences. GET /health/rag probes local generation and embedding availability.
- POST /chat/sessions accepts {"mode":"hybrid","scope":{"type":"all"}} or type documents with nonempty document_ids or sources with nonempty source_ids. GET /chat/sessions supports page and q. GET, PATCH and DELETE /chat/sessions/{key} read, change title, pinned, archived or mode, and erase respectively. GET the /export suffix for fresh JSON.
- POST /chat/sessions/{key}/stream accepts {"message":"What is the library policy?","request_id":"<new UUID>"}. Add previous with an earlier response UUID for revision. Each NDJSON line contains id and stage, optionally count or chunks, and done on termination. GET /ai/responses/{id} for status, answer, validation markers, authorized evidence, metrics, events and feedback. POST /ai/generations/{id}/cancel stops an active request.
- GET /ai/responses filters by page, mode, status, memory or retrieval. POST /ai/responses/{id}/feedback takes category, comment, expected and citation. GET /dashboard/ai?days=30 aggregates private activity.
- PUT /settings/conversations saves preferences. Administrators use GET /llm/models, POST /llm/test and PUT /settings/ai. Supply the complete settings object for test or update.
- Expect 401 for expired sessions, 403 for role or CSRF failures, 404 for inaccessible conversations, 409 for invalid state, 422 for invalid input and 429 for capacity. After streaming starts inspect the terminal stage for service or authorization failures.

## Phase 5

Use the same authenticated session, origin checks and X-Sieve header. These routes are under /api/v1/scanner unless otherwise indicated. IDs are UUIDs except for rule codes. Lists use p from 1 with ten rows per page.

|Method|Resource|Purpose|
|---|---|---|
|GET|/overview, /statistics, /health, /detectors|Scoped counts, heartbeat and ruleset|
|POST|/scans|Pass document and optionally version, memory, profile and selected codes|
|GET|/scans|Filter by active, document, version, memory, batch or status|
|GET|/scans/{id}, /coverage, /comparison, /findings under a scan|Result, run limits, comparison with optional previous ID, evidence|
|POST|/scans/{id}/cancel, /retry or /rescan|Change job lifecycle|
|POST, GET|/bulk and /bulk/{id}|Admin targets array and batch membership|
|GET|/findings|Filter by q, document, source, version, scan, severity, code, status, profile, start, end and current_only. Sort by Recent, Severity, Document or Unresolved|
|GET, POST|/findings/{id}, GET /reviews or POST /review under a finding|Read evidence and submit decision and reason|
|GET, PATCH|/rules, /rules/{code}, GET /rules/{code}/history|Admin changes accept enabled, severity and weight|
|GET, PATCH|/settings, GET /settings/impact|Admin policy and saved-policy readiness|

Under /api/v1 use GET /documents/{id}/security, /documents/{id}/scans and /memories/{id}/security. POST /documents/{id}/scan or /memories/{id}/scan for Full. Optional vid selects a document version. API docs describe accepted decisions and reasons. Scan requests can return an existing job. Out-of-scope resources return 404, role failures 403, competing profiles 409 and invalid configuration 422.

## Memory Firewall

All routes below use /api/v1/firewall. Use the existing session cookie. Send X-Sieve with value 1 for mutations. The existing origin checks apply. See [local OpenAPI](http://127.0.0.1:8000/docs) for typed inputs. Configuration mutations require the current revision, confirm set to true and a reason of 5–500 characters. A stale revision returns 409. Requests use justification and a server-selected policy reference. Reviews and revocation require a reason. Unknown fields in policy and change bodies are rejected.

|Routes|Behavior|
|---|---|
|GET /overview, /context|Authorized dashboard totals, current user change indicators and eligible purposes|
|GET /health, /readiness|Administrator diagnostics, scanner holds and observed impact|
|GET and PATCH /settings|Administrator configuration, subjects, sources, emergencies and rollout|
|GET and POST /policies|Administrator policy list with versions and append-only draft save by code|
|GET /policies/{policy_id}/versions|Immutable history|
|POST /policies/{version_id}/{action}|Publish latest, disable or archive. Use publish, disable or archive as the action|
|POST /validate-policy, /simulate|Validate and estimate scope or compare a subject against a saved proposal|
|GET /purposes/available|Currently enabled and assigned purposes only|
|GET and POST /purposes|Administrator registry and assignment history, create or update by code|
|POST /purposes/{id}/assign, /assignments/{id}/revoke|Time-bounded role or individual assignment and revocation|
|GET /classifications, /resources/{version}|Authorized current versions or a version-specific access summary|
|POST /classifications|Administrator classification of up to 100 current versions|
|GET /decisions|Ten rows per page, p, q, operation, mode, evaluated, enforced, purpose, start, end and oldest. Admin adds subject, level and rule. Details are embedded|
|GET and POST /access-requests|List authorized requests including grants or submit an eligible request|
|POST /access-requests/{id}/{action}|Approve, reject or cancel using lowercase action names|
|GET /grants, POST /grants/{id}/revoke|List authorized grants or revoke as administrator|
|GET and POST /emergency, POST /emergency/{id}/release|Administrator inspection, activation and release|

Version restore saves a copy using POST /policies. Settings impact uses GET /readiness. The AI conversation creation body accepts purpose and justification. Later messages use the server-side binding. Interactive memory clients send X-Purpose and an optional URL-encoded X-Justification. Neither header can assert role, ownership, classification, scan status or a grant.

## Phase 7

Authenticated routes under /api/v1/dependencies use the same cookies, X-Sieve, X-Purpose and X-Justification as the memory views. Consult [OpenAPI](http://127.0.0.1:8000/docs) for the typed graph schema.

| Method | Path within group | Result |
|---|---|---|
| GET | /overview, /health | Mode, revision, type and relationship lists and requester queue size |
| POST | /search | Type, text and page to ten visible records within the bounded search window |
| GET | /nodes/{kind}/{key} | Reauthorized single projection |
| POST | /graph, /impact, /paths, /simulate, /consistency/check | Same bounded engine. Set direction, depth, destination and scenario in the body. The response includes timeline, impact, paths, issues and coverage. |
| POST | /export?format=json or /export?format=csv | Fresh authorization and attachment |
| GET, POST | /jobs | Own paged status list or enqueue a bounded check |
| GET | /jobs/{key} | Fresh analysis for a finished job |
| POST | /jobs/{key}/cancel, /jobs/{key}/retry | Requester-only state transition |

For a lineage query supply root with type response and id from the authorized inspector, direction reverse and depth 8. A destination has the same shape as root. An unavailable root returns a neutral refusal. No path is represented by an empty paths array. Recheck coverage before interpreting counts.
