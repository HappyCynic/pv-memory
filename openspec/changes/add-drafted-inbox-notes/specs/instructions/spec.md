# Spec Delta: instructions

## ADDED Requirements

### Requirement: Drafting step
WHEN a client's scope allows `inbox_draft` and the client may write and record verdicts, THE SYSTEM SHALL add to its inbox review step a sentence saying to file facts from documents or transcripts with `memory_draft_note` first (the tool's description carries the rest of the procedure); WHEN the scope does not allow it, the sentence SHALL be absent.

#### Scenario: Step follows scope
- **WHEN** instructions are generated for a client allowed `inbox_draft` and for one that is not
- **THEN** only the first names `memory_draft_note`, and the template's `claude`, which may draft, stays within its 1,500-character budget
- Proof: `test_instructions__drafting_step__step_follows_scope`
