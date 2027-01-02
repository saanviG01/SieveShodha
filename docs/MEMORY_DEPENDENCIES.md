# Recorded relationships

Arrows follow origin to downstream record. Reverse exploration follows those same arrows backwards. A source snapshot on a version is distinct from today's document source. Only the snapshot establishes the version's recorded origin.

| Relationship | Basis |
|---|---|
| SOURCE_OF, SNAPSHOT_SOURCE | Current document source and recorded version provenance respectively |
| HAS_VERSION, VERSION_SUCCESSOR, RESTORED_FROM | Document reference, consecutive numbers within one document, explicit old version to restored copy |
| PROCESSED_BY, EXTRACTED_AS, PUBLISHED | Version to job, version to extraction, job to extraction |
| CONTAINS_SECTION, CONTAINS_CHUNK, GENERATED_MEMORY | Extraction to section or chunk, chunk to segment |
| EMBEDDED_AS, PRODUCED_GENERATION, MODEL_FOR | Memory, embedding job or model to the exact generation |
| RETURNED_IN | Generation to request through a ranked result |
| REQUEST_FOR | Request to response attempt |
| RETRIEVED_FOR_RESPONSE, SELECTED_FOR_CONTEXT, CONTEXT_REFERENCE, PROVIDED_TO_MODEL, CITED_BY | Original generation to response through a manifest, with separate states and validated publication markers |
| SCANNED_BY, HAS_FINDING, REVIEWED, EVALUATED_BY | Version or memory to scan, scan through result to finding, finding to review, version to recorded firewall decision |

Confirmed and dismissed pairs are unordered human decisions. Cosine similarity, matching segment digests and shared provenance are associations only. Neither retrieval nor model delivery proves influence. A finding does not determine the safety of connected records.

Optional LOCATION_OVERLAP connects a chunk and a finding when the stored extraction and normalized offsets overlap. POTENTIAL_CONFLICT and DUPLICATE_CANDIDATE connect a finding and its authorized scanner peer version. All three are non-derivation links. Exact matches compare segment digests. Similarity uses pgvector cosine over the same active model, up to six roots per layer, 100 recent candidates per root and ten results. SHARED_CONTENT indicates a common extraction. Human review takes precedence over computed candidates.
