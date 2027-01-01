# Policy authoring and precedence

Open Memory Firewall → Policies → Create policy. Choose a template or a custom definition. Enter a stable lowercase code, name, optional effective window, subject, resources, purposes, controls, operations and effect. Preview, save a draft, simulate a specific user and version, then confirm publication after reviewing overlap and estimated resource scope.

A policy code identifies one logical policy. A save appends a numbered immutable version. Editing an active policy leaves its published version in force until publication. Restore copies an earlier definition into another draft. Duplicate needs a distinct code. Disable retains history. Archiving ends future publication.

## Conditions

A populated selector requires equality, a list means membership, and excluded purposes mean non-membership. Empty lists match any. Selectors combine with AND. Time intervals include the start and exclude the end. User IDs, administrator or user roles, owner scope, document, version, source, category, memory type, classification and purpose are supported. Obligations can require verified source, classification, a justification, a current scan or an unresolved severity threshold. Obligations on matching rules are cumulative. Validation rejects unknown fields and invalid operations. There is no script or SQL evaluator.

The builder includes verified source, current inspection, critical findings, confidential, restricted review, general assistance, unclassified, evidence and maintenance templates. Templates require administrator review. No policy or assignment is activated by migration. Ownership, current processing, integrity, manual approval, mandatory scanner requirements and grant expiration are built in.

## Evaluation

1. Check authentication, resource rights, emergency restrictions and the existing memory eligibility service.
2. Sort applicable definitions by descending priority then stable version ID. A higher priority cannot displace a mandatory control or deny.
3. Any applicable deny, failed mandatory control or missing permission prevents approval. Missing classification or invalid configuration produces an indeterminate outcome when no denial already applies.
4. Every applicable review must be satisfied. A grant can satisfy only its own grantable review. It cannot provide the separate allow. A non-grantable review requires a change to the underlying policy or conditions.
5. Enforce permits only an explicit allow with every other check satisfied. Monitor records the proposed outcome separately. See the [truth table](FIREWALL_TESTING.md).

For a research example, assign Research and Analysis to the user and classify the synthetic version Confidential. Create an ALLOW for that document and that purpose covering both search operations, context, generation, publication, history, evidence and citation. Add view, graph and export operations only when intended. To require temporary search approval add a second REVIEW_REQUIRED rule on MEMORY_SEARCH with grantable enabled. Use a separate maintenance allow for the four build operations.

Overlap analysis compares selectors, schedules and operation sets. Identical conditions with opposing effects are distinguished from possible intersections. Counts are resource estimates and may include users without assignments or documents that fail mandatory controls.
