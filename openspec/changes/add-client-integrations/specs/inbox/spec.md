# Spec Delta: inbox

## Purpose
Turns notes the user writes in the core store's inbox, including "Memory candidates" blocks pasted from read-only clients, into first-party memory through a write-capable agent and the user's review, without running an extraction model on the server.

## ADDED Requirements

### Requirement: Inbox notes read
THE SYSTEM SHALL read each text note in the core store's inbox as an inbox note with a stable id, its text, its revision, an optional sensitivity label, and whether it has been ingested; the inbox's own README and non-text files SHALL NOT be inbox notes.

#### Scenario: Plain note read
- **WHEN** the inbox holds a note with no frontmatter whose text is "Jane Doe prefers tea"
- **THEN** it is read as an inbox note with that text, not ingested, and an id that stays the same while the note's path does
- Proof: `test_inbox__inbox_notes_read__plain_note_read`

#### Scenario: README and files excluded
- **WHEN** the inbox holds its README and a PDF beside one note
- **THEN** only the note is an inbox note
- Proof: `test_inbox__inbox_notes_read__readme_and_files_excluded`

### Requirement: Pending notes reviewed
WHILE an inbox note is not ingested, THE SYSTEM SHALL list it in the review queue as kind `inbox`, with its id, its full text as the statement, its revision and the verdicts `approve`, `reject` and `skip`, only to clients whose read labels include the note's label (the deployment's default label when the note has none).

#### Scenario: Pending note listed
- **WHEN** the inbox holds one ingested and one pending note and a client that may record verdicts asks for inbox items
- **THEN** it gets the pending note with kind `inbox` and its revision, and not the ingested one
- Proof: `test_inbox__pending_notes_reviewed__pending_note_listed`

#### Scenario: Label limits the queue
- **WHEN** a pending note is labelled `health` and a client whose read labels exclude `health` asks for pending items
- **THEN** the note is not listed and is not counted in that client's pending review count
- Proof: `test_inbox__pending_notes_reviewed__label_limits_the_queue`

### Requirement: Inbox claims quote a pending note
WHEN a client stores a claim with `source_kind: user_inbox`, THE SYSTEM SHALL accept it only if its `user_quote` appears verbatim, ignoring surrounding whitespace, in a pending inbox note the client can read, and otherwise SHALL refuse the claim under rule `inbox_quote_found`, naming the rule and saying to quote the note's own words.

#### Scenario: Quote from a pending note accepted
- **WHEN** a client stores a `user_inbox` claim quoting a line of a pending note
- **THEN** the claim is accepted with first-party trust and routed by the writer's scope
- Proof: `test_inbox__inbox_claims_quote_a_pending_note__quote_from_a_pending_note_accepted`

#### Scenario: Quote not in the inbox refused
- **WHEN** a client stores a `user_inbox` claim whose quote is in no pending note, or only in an ingested one
- **THEN** the claim is refused under `inbox_quote_found` and nothing is logged
- Proof: `test_inbox__inbox_claims_quote_a_pending_note__quote_not_in_the_inbox_refused`

### Requirement: Verdict settles the note
WHEN the user's verdict on an inbox item is `approve` or `reject` for the note's current revision, THE SYSTEM SHALL mark the note ingested in the next flush, setting only `ingested: true` and leaving the note's text and other fields unchanged; a `skip` SHALL leave it pending, and a verdict for an older revision SHALL be refused as stale.

#### Scenario: Approved note marked ingested
- **WHEN** the user approves a pending note at its current revision and the flusher runs
- **THEN** the note carries `ingested: true`, its text is unchanged, and it no longer appears in the review queue
- Proof: `test_inbox__verdict_settles_the_note__approved_note_marked_ingested`

#### Scenario: Edited note's old revision refused
- **WHEN** the user edits a note after the agent showed it, and the agent records a verdict with the old revision
- **THEN** the verdict is refused as stale and the note stays pending
- Proof: `test_inbox__verdict_settles_the_note__edited_notes_old_revision_refused`

#### Scenario: Skip leaves it pending
- **WHEN** the user skips a pending note
- **THEN** it stays pending and is listed again on the next review
- Proof: `test_inbox__verdict_settles_the_note__skip_leaves_it_pending`

### Requirement: Triage follows scope
THE SYSTEM SHALL let any client triage the inbox as far as its scope allows, with no client special-cased by name: a client sees pending notes within its read labels, records their facts only if its write mode is not `none` (routed by that write mode), and settles notes only if its scope allows verdicts.

#### Scenario: Any permitted client triages
- **WHEN** a client other than `claude` whose scope has write mode `direct` and `verdicts: true` records a claim quoting a pending note and approves the note
- **THEN** the claim is stored and the note is marked ingested in the next flush, exactly as for any other permitted client
- Proof: `test_inbox__triage_follows_scope__any_permitted_client_triages`

#### Scenario: Read-only client sees but cannot triage
- **WHEN** a client whose write mode is `none` and whose scope does not allow verdicts asks for pending items and stores a `user_inbox` claim
- **THEN** it sees the note with no allowed verdicts, and the claim is refused by its scope
- Proof: `test_inbox__triage_follows_scope__read_only_client_sees_but_cannot_triage`

#### Scenario: Quarantined client's inbox claims wait for review
- **WHEN** a client whose write mode is `quarantine` records a claim quoting a pending note
- **THEN** the claim lands in quarantine like that client's other writes
- Proof: `test_inbox__triage_follows_scope__quarantined_clients_inbox_claims_wait_for_review`

