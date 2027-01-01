# Built-in rules

The registry in backend/app/services/security/registry.py lists the offline checks. Rule edits append a revision and record the authenticated administrator. Administrators can toggle a check, choose severity, change its weight from 0 to 10 or restore defaults. Required checks must run even when disabled by mistake. An unavailable required check prevents enforcement eligibility.

|Code|Default|Method and boundary|
|---|---|---|
|integrity|Critical|Compare stored file and extraction digests, including existing blocks. Missing text alone yields incomplete coverage.|
|source|Low|Check linked source and owner verification. The existing source editor clears verification. No independent revocation flag exists.|
|instructions|High|English assistant-directed and policy-related phrases. Nearby training and quotation cues suppress some examples. Intent is unknown.|
|sensitive|Medium|Format checks for email, phone, identification, financial and card candidates, street addresses and labeled records. Organization labels are escaped literals followed by a separator. No validation of identities.|
|credentials|High|Assignment, key header, connection string and bearer indicators. No authentication or network requests.|
|hidden|Low|Control characters, unusual repetitions and extraction warnings. No OCR, rendering, macro execution, hidden style or object inspection.|
|duplicates|Informational|SHA-256, repeated lines, token Jaccard and available MiniLM segment matches. Token overlap and cosine are estimates.|
|conflict|Medium|Match near-identical English sentence templates with differing numbers, times, ISO dates or conditions. Requires matching category and tags and an approved peer. Existing semantic matches prioritize comparisons. Does not determine truth.|
|policy|High|Restricted document category or missing required verification. Live coverage, review and freshness are evaluated separately.|
|nlp|Medium|Unavailable and off by default. No Presidio or language model integration is configured. Enabling it reports incomplete coverage.|

Comparisons use up to 40 recent current, same-owner, non-rejected, intact, processed versions. Peer text is limited to 12,000 characters per version. Only already published active vectors are compared, with a bounded source position and 30 top pairs. New embeddings alone do not trigger a rescan. Different wording, context in separate sections and department or period qualifiers outside the matched sentence can cause misses or false positives. Check both originals. Do not infer full corpus coverage.

New detectors need a registry entry, a callable yielding fixed descriptions and positions, a revision bump, tests and an explicit coverage policy. Never include extracted values in evidence, errors or logs.

