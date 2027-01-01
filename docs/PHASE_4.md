# Phase 4 · Private knowledge assistant

Start with [LLM setup](LLM_SETUP.md), [workspace](AI_WORKSPACE.md) and [evaluation](AI_EVALUATION.md). The public app stays on localhost. Sign in to use the assistant. The original memory and document workflows remain independent of Ollama.

## Implementation inventory

- Added backend/app/chat.py for authenticated conversations, generation lifecycle, reports, retention, usage and administration. Added chat_db.py, migrations/versions/bade210e6c8b_chat.py, services/llm.py, services/rag.py, commands/check_llm.py and tests/test_chat.py.
- Extended app/main.py, migrations/env.py, commands/dev.py, requirements.txt and environment defaults. The existing HTTPX lock is 0.29.0.
- Added frontend/src/pages/AI.tsx, src/ai.css, tests/ai.spec.ts and scripts/setup-llm.sh. Updated package.json and lockfile for react-markdown 10.1.0, remark-gfm 4.0.1 and rehype-sanitize 6.0.0.
- Extended main.tsx, Library, Dashboard, Account, Memory, MemoryGraph and the workspace regression test. The existing shared query client, dialogs, auth and CSRF conventions are reused.

## Verification and startup

The local deployment uses [AI Assistant](http://localhost:5173/ai-workspace), [API](http://127.0.0.1:8000), [Swagger](http://127.0.0.1:8000/docs) and the loopback Ollama service on port 11434. Start the configured development stack from Git Bash with `./scripts/start-dev.sh`. See [README](../README.md) for dependency installation, backup, migration, tests and troubleshooting. See [API](API.md), [schema](DATABASE.md) and [roadmap](ROADMAP.md).

The baseline phases passed their browser regression workflows and the new Chrome scenario passed in a separate run. Screenshots are local and ignored by Git under .local/ai-*.png. No user documents were used to test inference. The deployment backup is .local/backup-20261231-141528.dpapi. Keep that file and the existing environment and private storage out of source control.

## Operating boundaries

The model writes an extractive answer. Each quote must exactly match a complete passage or sentence. Free-form synthesis is intentionally limited. The model can select irrelevant evidence or miss conflicts. See [grounding](RAG_ARCHITECTURE.md), [citations](CITATIONS.md), [attribution](RESPONSE_ATTRIBUTION.md) and [privacy](CONVERSATION_PRIVACY.md).

One interactive generation runs at a time. Full chat reads repeat eligibility checks for every attempt and can become expensive with long histories. Retrieval can finish in a worker thread after cancellation, but cannot publish a cancelled answer. A hard stop can leave a running record until cleanup marks it interrupted after eight minutes. Browser views refresh periodically, not by instantaneous revocation push.

The inspector shows a selectable relationship path per candidate. Historical comparisons use separate inspector views. There is no independent branch editor, causal analysis, automatic security classification or automatic memory modification. Current settings provide retention and optional follow-up context. There is no ephemeral chat mode, independent feedback expiry or independent archive expiry.
