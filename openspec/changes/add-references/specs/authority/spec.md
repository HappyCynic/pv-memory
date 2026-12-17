# Spec Delta: authority

## ADDED Requirements

### Requirement: Blocked write offers a reference
WHEN a write is blocked by a mastered predicate and the blocking domain lists `reference` in `memory_may_store` and the client's `may_write` includes `reference`, THE SYSTEM SHALL add to that hint's action that the client may store the user's statement under another predicate and cite the master's record in `references`.

#### Scenario: Hint names the reference alternative
- **WHEN** a client that may write references remembers an `event_time` claim for a calendar that allows references
- **THEN** nothing is stored and the hint's action mentions citing the record in `references`
- Proof: `test_authority__blocked_write_offers_a_reference__hint_names_the_reference_alternative`

#### Scenario: No mention without reference
- **WHEN** the blocking domain does not allow references
- **THEN** the hint's action does not mention references
- Proof: `test_authority__blocked_write_offers_a_reference__no_mention_without_reference`
