# Spec Delta: recall

## ADDED Requirements

### Requirement: References on get only
WHEN `memory_get` is called with `include: ["references"]`, THE SYSTEM SHALL return each Reference the record cites with its id, domain, authority, label, external id and status, or only its id and `found: false` when it is missing or outside the client's read labels; THE SYSTEM SHALL NOT return a Reference's `external_id` from `memory_recall`, `memory_search` or `memory_context`.

#### Scenario: Get includes references
- **WHEN** a client gets a claim citing a calendar reference, including references
- **THEN** the result lists the Reference with its domain, authority, label, external id and status
- Proof: `test_recall__references_on_get_only__get_includes_references`

#### Scenario: Recall never returns the external id
- **WHEN** a client recalls the claim, and recalls words in the Reference's label
- **THEN** the claim's item lists the Reference id, the Reference's item shows its label, and no item holds the external id
- Proof: `test_recall__references_on_get_only__recall_never_returns_the_external_id`

#### Scenario: Unreadable reference withheld
- **WHEN** a claim cites a Reference outside the client's read labels
- **THEN** `memory_get` with references returns only that Reference's id and `found: false`
- Proof: `test_recall__references_on_get_only__unreadable_reference_withheld`
