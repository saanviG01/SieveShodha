# Inspecting an answer

Each response_memory_links row records a retrieved candidate. Rank preserves the search order. Selected means considered for a slot after deduplication and passage limits. A selected item can still exceed the byte budget. The reference number records context order. Provided is recorded when model output first confirms processing. A failed or cancelled request before that point may have reached Ollama without confirmation. Cited requires a published, validated quote.

The manifest contains source, version, document, chunk, segment, content, generation and memory references, normalized positions, digest, scores and exclusion reason. Inspect the relationship path to follow the retrieval request to the response. These records describe observable application decisions. They do not prove causal influence or store hidden reasoning.

The immutable input references are stored separately from source content. A changed generation or deleted source can make the entire response unavailable. The current record must still match when viewed.

## Dependency inspection

Use View evidence lineage or a citation path in Response Inspector. [Lineage](KNOWLEDGE_LINEAGE.md) retains the original generation and independently shows selection, context reference, confirmed delivery and validated citation. A withheld answer cannot contribute a visible private response node.
