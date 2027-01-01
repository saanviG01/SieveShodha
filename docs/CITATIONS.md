# Evidence references

The backend assigns S1, S2 and subsequent labels to fitting passages within a single attempt. A model claim must identify an assigned source and supply a matching quote. Missing, malformed and unknown references or mismatched text withhold the entire answer. A conflict requires at least two distinct supplied labels. The application creates links from database identifiers only.

Published markers include answer offsets and quote offsets relative to the segment. Absolute normalized text positions are chunk start plus segment position. Page and section ranges come from overlapping extracted sections. A section is not necessarily a paragraph. Repeated text resolves to its first matching occurrence.

Open the badge to see the matching text, integrity, review, source verification, ranking and document links. Exact matching cannot establish relevance or truth. Markdown is sanitized and external links and images are disabled.
