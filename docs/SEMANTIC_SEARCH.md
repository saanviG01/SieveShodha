# Search and ranking

Semantic search embeds a local query and ranks eligible rows by pgvector cosine distance. Cosine similarity is 1 minus distance, between -1 and 1. A minimum of -1 permits unrelated results. Tune the cutoff on representative data. A similarity score establishes neither factual accuracy nor trust.

Keyword retrieval uses PostgreSQL websearch_to_tsquery, simple tokenization, to_tsvector and ts_rank_cd. It can run without the model files when published rows already exist. Hybrid search requests up to four times K per branch and sums 1/(60 + rank) for each contributing list. The threshold applies to the semantic branch. A keyword-only match can still contribute. Separate metrics identify the contributing branches. Date order sorts the selected matches. K defaults to 10 and cannot exceed 50.

The API accepts source, document, category, tag, format, memory type and creation date filters. The UI document selector lists up to 1,000 documents. Use the link on a document to scope its search. The library's simple text filter is separate from knowledge retrieval.

See tests/test_memory.py under backend for six English relevance judgments. Unicode segmentation checks preserve text. They do not establish multilingual retrieval quality. The model is English-oriented and vocabulary, domain and chunk boundaries affect recall.
