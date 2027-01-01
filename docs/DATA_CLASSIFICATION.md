# Data classification

Public is an internal usage designation. Existing library access is always required. Internal still needs a matching allow in Enforce. Confidential additionally needs an explicitly listed purpose. Restricted also needs a specific document or version allow and, for interactive operations, an applicable approved grant. Unclassified cannot pass strict authorization.

Use Classifications, select current versions, choose a level and confirm the exact selection with justification. Only administrators can change labels, including downgrades. Existing documents start Unclassified. A version without its own label provisionally inherits the most recent labelled ancestor by version number. A label applied to a later version does not relax older versions. Memory entries use the effective version label. Separate memory-level overrides are not implemented.

The resource_classifications table is append-only. A stable firewall_resources ID preserves the historical reference if the document is deleted. Its live reference then becomes null. Deletion removes current access and does not delete the history.
