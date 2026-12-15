# Spec Delta: instructions

## ADDED Requirements

### Requirement: Inbox step
WHERE a client's scope allows verdicts and writes, THE SYSTEM SHALL add to its generated review step that an inbox item's facts are recorded with `memory_remember` as `user_inbox` before the user's verdict is recorded, without growing the instructions it generates; the rule to quote the note's own words SHALL travel in the `memory_review` description, the protocol skill and the `inbox_quote_found` refusal. Other clients' instructions SHALL not mention the inbox step.

#### Scenario: Review step covers the inbox
- **WHEN** instructions are generated for a client that may record verdicts and write, and for one that may not record verdicts
- **THEN** only the first mentions `user_inbox`, and both fit the template's character budget
- Proof: `test_instructions__inbox_step__review_step_covers_the_inbox`
