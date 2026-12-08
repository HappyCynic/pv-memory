# Spec Delta: recall

## MODIFIED Requirements

### Requirement: Review queue
WHEN a client asks for pending items, THE SYSTEM SHALL return up to the limit of pending items within the client's read labels, filtered by the requested kinds: conflicts first, then quarantine items soonest to expire, inferences held for ratification, pin requests, records marked wrong or contradicted, and proposed skills by name, each with its kind, statement, content revision and the verdicts it allows, which are none when the client's scope does not allow verdicts.

#### Scenario: Pending items listed
- **WHEN** a store holds a pending quarantine item, a reviewed one and a proposed skill, and a client that may record verdicts asks for up to ten items
- **THEN** it gets the pending item and the proposal, each with its revision and allowed verdicts, and not the reviewed item
- Proof: `test_recall__review_queue__pending_items_listed`

#### Scenario: Verdicts follow scope
- **WHEN** a client whose scope does not allow verdicts asks for pending items
- **THEN** each item lists no allowed verdicts
- Proof: `test_recall__review_queue__verdicts_follow_scope`

#### Scenario: Write-path items listed
- **WHEN** the log holds a conflict, a held inference and a pin request
- **THEN** the review lists the conflict first, then the inference with verdict `ratify`, then the pin request, each with its revision
- Proof: `test_recall__review_queue__write_path_items_listed`
