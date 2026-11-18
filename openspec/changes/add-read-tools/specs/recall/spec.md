# Delta for recall

## ADDED Requirements

### Requirement: Record get
WHEN a client asks for one record by id, THE SYSTEM SHALL return it only if it passes the read gate in historical mode, with its evidence, its history and its lineage on request, and SHALL answer an unknown or withheld id with the same not-found result, so the answer never reveals that a withheld record exists.

#### Scenario: Superseded claim with history
- **WHEN** a client gets a claim that a newer claim superseded, including its history
- **THEN** the result holds the claim with its validity window and, under history, both versions of that subject and predicate, oldest first
- Proof: `test_recall__record_get__superseded_claim_with_history`

#### Scenario: Withheld record not found
- **WHEN** a client gets a quarantined item, a claim outside its read labels, and an id that does not exist
- **THEN** all three return the same not-found result
- Proof: `test_recall__record_get__withheld_record_not_found`

### Requirement: Review queue
WHEN a client asks for pending items, THE SYSTEM SHALL return up to the limit of pending quarantine items, soonest to expire first, then proposed skills by name, within the client's read labels, each with its kind, statement, content revision and the verdicts it allows, which are none when the client's scope does not allow verdicts.

#### Scenario: Pending items listed
- **WHEN** a store holds a pending quarantine item, a reviewed one and a proposed skill, and a client that may record verdicts asks for up to ten items
- **THEN** it gets the pending item and the proposal, each with its revision and allowed verdicts, and not the reviewed item
- Proof: `test_recall__review_queue__pending_items_listed`

#### Scenario: Verdicts follow scope
- **WHEN** a client whose scope does not allow verdicts asks for pending items
- **THEN** each item lists no allowed verdicts
- Proof: `test_recall__review_queue__verdicts_follow_scope`
