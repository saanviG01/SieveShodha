# Memory Explorer

Open Explore on a memory to center its Cytoscape graph. Select a node or keyboard-accessible connection, follow the link, filter by relationship or fit the graph. Blue nodes identify the source, document, document version or chunk. Teal nodes represent authorized entries. Nearby entries come from shared documents and chunks or earlier and later versions. These links express provenance, not a claim of causal influence.

The server derives edges from foreign keys at request time. It compares active, eligible entries from the same owner and model using SHA-256 equality or an adjustable cosine threshold, initially 0.85. Similarity is a candidate for review. There is no automatic merge. Neighborhoods and similarity hits are each bounded to 12 by default, at most 50. The graph is a one-hop view. Historical entries remain available for management.

## Review similar passages

Search by title or text. Center a memory, then choose Similar or Exact duplicate and select a connection to compare passages. Dashed edges indicate suggestions. Confirm or dismiss a suggestion from the comparison. The current decision is symmetric, so the other passage shows the same decision. Dismissed suggestions only appear under Dismissed relationship and can be confirmed later. Same-document and same-chunk links remain independent.

Both passages must be active and share an owner and compatible revision. A new pair must meet the configured threshold or match by digest. A re-embedding preserves the decision for the immutable text pair. The stored evidence records the generations and score at decision time, while the graph computes the current score. Each decision appears on both timelines.
