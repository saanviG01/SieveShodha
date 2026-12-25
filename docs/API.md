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
