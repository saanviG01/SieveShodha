# Conversation privacy

Only the owner can read, modify, inspect, report on or export a conversation. Chat data remains sensitive in PostgreSQL and backups. Questions, titles, validated answers, quotations, identifiers, performance and feedback are retained together. Raw provider requests, private reasoning and raw failed outputs are not logged. Audit metadata uses operation names and identifiers.

Chats expire by default 90 days after creation or the latest question. The retention setting applies on creation and subsequent questions. Archived chats use the same clock. Reads exclude expired rows. A background task checks once per minute while the API runs. Deletion cascades through responses, evidence and feedback. Minimal audit records and separate Phase 3 retrieval history remain subject to their own policy.

When evidence is unavailable, protected answers, quotations, feedback and passages are withheld on subsequent reads and exports. Your own questions and titles remain. Removing a source cannot recall prior exports, copies, backups or text already displayed. Exported JSON must be protected separately. No conversation is promoted into permanent memory.
