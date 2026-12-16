# Spec Delta: instructions

## ADDED Requirements

### Requirement: Drafting step
WHEN a client's scope allows `inbox_draft`, THE SYSTEM SHALL add to its generated instructions a step saying to file candidate facts from documents and transcripts with `memory_draft_note`, record them from the note as `user_inbox`, and record changed lines again after the user edits the note, before asking for the note's verdict; WHEN the scope does not allow it, the step SHALL be absent.

#### Scenario: Step follows scope
- **WHEN** instructions are generated for a client allowed `inbox_draft` and for one that is not
- **THEN** only the first carries the drafting step, and both stay within their character budget
- Proof: `test_instructions__drafting_step__step_follows_scope`
