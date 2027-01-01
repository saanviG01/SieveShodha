# Review priority

The peak-1 policy assigns each distinct detector its severity floor plus a weight of 0–10. Informational findings always contribute zero. The default floors are Low 1, Medium 25, High 50 and Critical 75. Administrators may adjust the strictly increasing floors, keeping Low at 1. Zero means no scored evidence. Informational findings remain visible.

Use the largest contribution and add three points for each additional distinct contributing detector, capped at twelve extra points and 100 overall. Risk bands start at the configured floors. Repeated evidence from the same detector adds no points. The evidence key includes detector, title, location and related version within the scan. Distinct locations remain reviewable.

For example, three default credential matches contribute 50 together. One sensitive identifier adds three, giving 53 High. A critical integrity indicator alone gives 75. A duplicate alone gives zero with a finding. No probability of malice is inferred. Confidence describes the matching method and has no numeric effect.

Failed jobs have no assessment. Partial results have a null score. Coverage is relative to the requested profile. Enforcement checks required runs separately. Reviews affect disposition and eligibility while preserving the stored score and policy breakdown.

