# inbox Specification

## Purpose

Turns notes the user writes in the core store's inbox, including "Memory candidates" blocks pasted from read-only clients, into first-party memory through a write-capable agent and the user's review, without running an extraction model on the server.

## Requirements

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
WHEN the user's verdict on an inbox item is `approve` or `reject` for the note's current revision, THE SYSTEM SHALL mark the note ingested in the next flush, setting only `ingested: true` and the pinned `id`, leaving the note's text and other fields unchanged, and moving it out of the inbox into the archive of settled notes; a `skip` SHALL leave it pending, and a verdict for an older revision SHALL be refused as stale.

#### Scenario: Approved note marked ingested
- **WHEN** the user approves a pending note at its current revision and the flusher runs
- **THEN** the note is archived out of the inbox carrying `ingested: true`, its text is unchanged, and it no longer appears in the review queue
- Proof: `test_inbox__verdict_settles_the_note__approved_note_marked_ingested`

#### Scenario: Drafted and settled before one flush
- **WHEN** a client drafts a note and the user rejects it before the flusher runs
- **THEN** the flush writes the note straight into the archive, not the inbox
- Proof: `test_inbox__verdict_settles_the_note__drafted_and_settled_in_one_flush_archived`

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

### Requirement: Drafted notes
WHEN a client whose scope's `may_write` includes `inbox_draft` calls `memory_draft_note` with a body, a source kind and a label it may read, THE SYSTEM SHALL file an inbox note carrying `drafted_by` (the client), `source_kind`, the optional `about`, and a pinned id, and SHALL create no claim; WHEN the scope does not allow `inbox_draft`, the body holds a secret, or the label is not one the client reads, THE SYSTEM SHALL refuse with an agent-readable refusal naming the rule.

#### Scenario: Draft filed, no claim
- **WHEN** a client allowed `inbox_draft` drafts a note from a document about Acme Corp
- **THEN** the receipt names an `inb-` id, `memory_review` lists the note with `drafted_by` and `about`, and no claim exists
- Proof: `test_inbox__drafted_notes__draft_filed_no_claim`

#### Scenario: Draft outside scope refused
- **WHEN** a client whose `may_write` lacks `inbox_draft` drafts a note
- **THEN** it is refused under `scope_allows`, naming the kinds it may write, and nothing is logged
- Proof: `test_inbox__drafted_notes__draft_outside_scope_refused`

#### Scenario: Draft with a secret refused
- **WHEN** a draft's body holds an API key
- **THEN** it is refused under `no_secret` and nothing is logged
- Proof: `test_inbox__drafted_notes__draft_with_a_secret_refused`

#### Scenario: Hand-pasted draft recognised
- **WHEN** the user writes a note whose front matter carries `drafted_by: meeting-tool`
- **THEN** it is read as a drafted note, exactly as one filed through `memory_draft_note`
- Proof: `test_inbox__drafted_notes__hand_pasted_draft_recognised`

### Requirement: Drafted claims held
WHEN a `user_inbox` claim's quote is found only in pending notes that carry `drafted_by`, THE SYSTEM SHALL store it held for the note's verdict with `attribution: derived`, `trust: client-inferred` and the quote in `note_quote`, SHALL NOT store the quote as `user_quote`, and SHALL NOT return it from recall; WHEN the quote is also in a pending note without `drafted_by`, THE SYSTEM SHALL store the claim as the user's statement.

#### Scenario: Claim from a drafted note held
- **WHEN** a client remembers a `user_inbox` claim quoting a line of a drafted note
- **THEN** the receipt has route `held`, the claim has `note_quote` and no `user_quote`, and recall does not return it
- Proof: `test_inbox__drafted_claims_held__claim_from_a_drafted_note_held`

#### Scenario: User-written note wins
- **WHEN** the quoted line is in both a drafted note and a note the user wrote
- **THEN** the claim is stored `user-stated` with `user_quote`, and its evidence names both notes
- Proof: `test_inbox__drafted_claims_held__user_written_note_wins`

### Requirement: Note lineage
WHEN a client stores a `user_inbox` claim, THE SYSTEM SHALL record the id of each pending note containing its quote in the claim's `evidence`, and SHALL pin each such note's id in its front matter, with `ingested: false`, if the note carries no `ingested` field yet.

#### Scenario: Claim cites its note
- **WHEN** a client remembers a `user_inbox` claim quoting a user-written note
- **THEN** the claim's evidence holds the note's `inb-` id, and after a flush the note's front matter holds the same id and `ingested: false`
- Proof: `test_inbox__note_lineage__claim_cites_its_note`

#### Scenario: Moved note keeps its id
- **GIVEN** a note whose id is pinned
- **WHEN** the user moves it to another folder in the inbox
- **THEN** it is read with the same id, and the claims citing it still resolve to it
- Proof: `test_inbox__note_lineage__moved_note_keeps_its_id`

### Requirement: Review revision covers the user's content
THE SYSTEM SHALL compute an inbox note's review revision from its body and the fields the user owns (`sensitivity`, `drafted_by`, `about`, `source_kind`), excluding the `id` and `ingested` fields pv-memory sets.

#### Scenario: Pinning the id keeps the revision
- **GIVEN** a note shown in review at revision R
- **WHEN** a claim citing it pins its id and the flusher runs
- **THEN** a verdict with revision R is accepted
- Proof: `test_inbox__review_revision__pinning_the_id_keeps_the_revision`

### Requirement: Approval settles the note's claims
WHEN the user approves an inbox note, THE SYSTEM SHALL ratify each held claim citing it whose quote is still in the note, clearing ratification, setting `trust: first-party` and `verdict_rev` to the approved revision, keeping `attribution: derived` and superseding as a live write would; and SHALL reject each citing claim whose quote is no longer in the note.

#### Scenario: Approval ratifies drafted claims
- **GIVEN** a drafted note with two held claims
- **WHEN** the user approves the note
- **THEN** both claims are recalled with `trust: first-party`, `attribution: derived` and `verdict_rev` equal to the approved revision
- Proof: `test_inbox__approval_settles_the_notes_claims__approval_ratifies_drafted_claims`

#### Scenario: Removed line's claim rejected on approval
- **GIVEN** a drafted note with two held claims, and the user deletes one claim's line before approving
- **WHEN** the user approves the edited note at its new revision
- **THEN** the remaining claim is ratified and the other is rejected and never recalled
- Proof: `test_inbox__approval_settles_the_notes_claims__removed_lines_claim_rejected`

### Requirement: Rejection retracts the note's claims
WHEN the user rejects an inbox note, THE SYSTEM SHALL mark every claim citing it `ratification: rejected`, whoever wrote the note, and SHALL clear the supersession fields those claims set.

#### Scenario: Reject retracts a user-written note's claims
- **GIVEN** a user-written note whose claim is live and superseded an older value
- **WHEN** the user rejects the note
- **THEN** the claim is no longer recalled, the older value is current again, and its `superseded_by` is cleared
- Proof: `test_inbox__rejection_retracts_the_notes_claims__reject_retracts_user_written_claims`

### Requirement: Drafted notes carry references
WHEN `memory_draft_note` cites `references`, THE SYSTEM SHALL gate them as a claim's are, create or reuse them with the note's label, and record their ids on the note; WHEN a claim is recorded from a pending note that carries references, THE SYSTEM SHALL cite the note's references on the claim, with any the claim cites itself.

#### Scenario: Claim inherits the note's references
- **GIVEN** a note drafted from a meeting, citing its calendar event
- **WHEN** a client records a line of the note with `memory_remember`
- **THEN** the held claim carries the event's Reference id
- Proof: `test_inbox__drafted_notes_carry_references__claim_inherits_the_notes_references`

#### Scenario: Draft citing a domain not allowed refused
- **WHEN** a draft cites a domain whose `memory_may_store` lacks `reference`
- **THEN** it is refused under `references_allowed` and nothing is logged
- Proof: `test_inbox__drafted_notes_carry_references__draft_citing_a_domain_not_allowed_refused`

#### Scenario: References count in the review revision
- **WHEN** the user removes a reference from a pending note
- **THEN** the note's review revision changes
- Proof: `test_inbox__drafted_notes_carry_references__references_count_in_the_review_revision`
