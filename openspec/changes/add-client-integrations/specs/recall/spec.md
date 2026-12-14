# Spec Delta: recall

## ADDED Requirements

### Requirement: Inbox notes in the review queue
WHEN a client asks for pending items, THE SYSTEM SHALL list inbox notes not yet ingested as kind `inbox`, after configuration proposals and before records marked wrong or contradicted and proposed skills, within the same read-label and verdict rules as every other kind.

#### Scenario: Inbox notes after configuration proposals
- **WHEN** the queue holds a configuration proposal, a pending inbox note and a proposed skill
- **THEN** the review lists the configuration proposal, then the inbox note with kind `inbox` and verdicts `approve`, `reject` and `skip`, then the skill
- Proof: `test_recall__inbox_notes_in_the_review_queue__inbox_notes_after_configuration_proposals`

#### Scenario: Counted in pending review
- **WHEN** a client calls `memory_context` while one inbox note it may read is pending
- **THEN** `pending_review` counts that note
- Proof: `test_recall__inbox_notes_in_the_review_queue__counted_in_pending_review`
