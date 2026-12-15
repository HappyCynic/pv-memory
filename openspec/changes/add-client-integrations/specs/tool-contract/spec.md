# Spec Delta: tool-contract

## ADDED Requirements

### Requirement: Inbox review items
WHEN `memory_review` lists an `inbox` item, THE SYSTEM SHALL return it with its id, the note's text as the statement, the note's revision and the verdicts `approve`, `reject` and `skip`, as fields of the existing result; `memory_review`'s `kinds` input SHALL accept `inbox` as one more value, which keeps v1 compatible because it only accepts more.

#### Scenario: Inbox note in review
- **GIVEN** a pending inbox note "Jane Doe prefers tea"
- **WHEN** a client that may record verdicts calls `memory_review` with `kinds: ["inbox"]`
- **THEN** the item has kind `inbox`, the note's id and revision, that text as its statement and the three verdicts, and the call validates against the frozen contract plus the added enum value
- Proof: `test_tool_contract__inbox_review_items__inbox_note_in_review`
