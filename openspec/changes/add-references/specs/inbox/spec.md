# Spec Delta: inbox

## ADDED Requirements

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
