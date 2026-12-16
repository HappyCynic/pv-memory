# Spec Delta: recall

## ADDED Requirements

### Requirement: Inbox review lists recorded claims
WHEN the review queue returns an inbox item, THE SYSTEM SHALL include the note's `drafted_by`, `about` and `source_kind` when present, and the claims citing the note so far, each with its id, statement and a status of `held`, `live`, `rejected` or `no_longer_in_note`; THE SYSTEM SHALL NOT list a held claim citing a pending inbox note as a separate `override` item.

#### Scenario: Claims listed under their note
- **GIVEN** a drafted note with one held claim and one claim whose line the user has since deleted
- **WHEN** a client asks for inbox items
- **THEN** the note lists both claims, one `held` and one `no_longer_in_note`, and neither appears as an `override` item
- Proof: `test_recall__inbox_review_lists_recorded_claims__claims_listed_under_their_note`

### Requirement: Lineage names the inbox note
WHEN `memory_why` is called for a claim whose evidence names an inbox note, THE SYSTEM SHALL return the note's id, `about`, `drafted_by` and whether it is ingested; WHEN the claim carries `note_quote`, THE SYSTEM SHALL return it as `note_quote` and SHALL mark `user_quote` unknown with the reason that a client drafted the words.

#### Scenario: Drafted claim's lineage
- **GIVEN** an approved drafted claim
- **WHEN** a client asks why
- **THEN** the evidence names the note with its `drafted_by`, `note_quote` holds the quoted line, and `user_quote` is marked unknown naming the drafting client
- Proof: `test_recall__lineage_names_the_inbox_note__drafted_claims_lineage`
