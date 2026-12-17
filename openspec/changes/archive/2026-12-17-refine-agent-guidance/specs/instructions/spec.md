# Spec Delta: instructions

## ADDED Requirements

### Requirement: Room within the budget
THE SYSTEM SHALL generate instructions that, for a client allowed every write kind and verdicts against a registry of twelve domains across four masters, fit the default character budget with room for one 100-character pinned constraint, while still stating every rule.

#### Scenario: Worst case fits with a pin
- **WHEN** such a client's instructions are rendered with one 100-character pin
- **THEN** the pin is included, the text fits 1,500 characters, and it still names memory_context, memory_recall, authority_hints, memory_remember, user_quote, memory_log_episode, memory_feedback, memory_supersede, memory_forget, memory_review, memory_verdict, user_inbox, memory_draft_note and the onboarding prompt
- Proof: `test_instructions__room_within_the_budget__worst_case_fits_with_a_pin`
