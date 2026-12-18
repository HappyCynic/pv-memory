# Spec Delta: recall

## ADDED Requirements

### Requirement: Currency across aliases
THE SYSTEM SHALL resolve currency for one-value predicates per entity, treating a claim whose subject is an alias of an entity as that entity's, and SHALL NOT return a claim marked `merged_into` from current-mode recall.

#### Scenario: Alias-written claim supersedes
- **GIVEN** an entity `john-doe` with alias `jon-doe`, and one-value claims under both subjects
- **WHEN** a client recalls the predicate in current mode
- **THEN** only the latest claim of the two is returned
- Proof: `test_recall__currency_across_aliases__alias_written_claim_supersedes`

### Requirement: Alias review items
WHEN an alias proposal is pending and within the client's read labels, `memory_review` SHALL list it with kind `alias`, its id and revision, a question naming both entities, the claims under the proposed alias, and the verdicts `approve`, `reject` and `skip`.

#### Scenario: Alias proposal in review
- **WHEN** a near-miss filed a proposal and a client that may record verdicts calls `memory_review` with `kinds: ["alias"]`
- **THEN** the item asks whether `jon-doe` is the same as `john-doe` and lists the claim that raised it
- Proof: `test_recall__alias_review_items__alias_proposal_in_review`
