# Document processing

The upload API checks name, MIME, extension, size and format signatures. DOCX archives are limited to 2,000 entries and 64 MiB expanded. XML inspection uses defusedxml. A worker runs the extraction and chunking code in a child process using byte input. No file content becomes a command, HTML or a URL request.

| Format | Extraction and location |
|---|---|
| PDF | pypdf reads page text, author, subject, title, producer and dates. Encrypted files fail. Missing text on any page produces an OCR warning and partial status. |
| DOCX | python-docx visits body paragraphs, headings, lists and table rows in order. It preserves available core properties. Logical sections replace unreliable page numbers. |
| TXT | UTF-8 including BOM, BOM-marked UTF-16 and constrained charset-normalizer fallback for Windows-1252 and Latin-1. Sections preserve line numbers. Ambiguous encodings can be misidentified. |

Raw extraction is decoded Unicode. PDF and DOCX section separators are generated during extraction. NULs cannot be stored in PostgreSQL text and are replaced with the Unicode replacement character. The binary file remains the authoritative original. NFC-v1 standardizes line endings, controls and spaces, trimming sections and limiting runs of blank lines. Each section stores raw and normalized half-open code point offsets, with one-based positions.

NLTK WordPunctTokenizer runs offline. It counts word and punctuation tokens independently of whitespace-based word counts. Structure mode targets 500 tokens with 75 tokens of overlap. It prefers paragraph boundaries then sentence punctuation in the last third of a window, always advancing at least one token. Fixed mode takes the full token window. Chunk text is the exact normalized slice between the first and last token. Each chunk stores a SHA-256 digest, counts and location. Jobs snapshot tokenizer, version, settings and configuration ID.

Default limits are 500 PDF pages, two million characters, 50,000 sections, 20,000 chunks and twelve million cumulative chunk characters. Limits or parsing errors fail the job with a safe message. Queued includes held work, Processing means a lease is active, Completed means an extraction was published, Partially Completed indicates warnings, Failed leaves prior output in place and Cancelled stops future work on that job.

