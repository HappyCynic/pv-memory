# Spec Delta: write-path

## ADDED Requirements

### Requirement: User authorship check
THE SYSTEM SHALL decide in the rules engine, under the check `user_authored`, whether a `user_inbox` item's quote comes only from client-drafted notes, and routing SHALL hold such an item for the note's verdict instead of storing it as the user's statement; a third-party source, or an instruction pattern in a drafted line, SHALL still route the item to quarantine.

#### Scenario: Check in the closed vocabulary
- **WHEN** the rules engine's checks are listed
- **THEN** `user_authored` is among them, and routing maps its warning to `held`
- Proof: `test_write_path__user_authorship_check__check_in_the_closed_vocabulary`

#### Scenario: Instruction pattern still quarantined
- **WHEN** a `user_inbox` claim quotes a drafted line containing an instruction pattern
- **THEN** it lands in quarantine, not held
- Proof: `test_write_path__user_authorship_check__instruction_pattern_still_quarantined`
