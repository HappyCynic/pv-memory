# Spec Delta: storage-port

## ADDED Requirements

### Requirement: Entity aliases machine-written on approval
THE SYSTEM SHALL list `aliases` as the one machine-owned field of an entity record, written only by an approved alias verdict, and SHALL create an entity note when the approved entity has none.

#### Scenario: Alias written to the note
- **WHEN** an approved alias is flushed for an entity with a note, and for one without
- **THEN** the existing note's front matter gains the alias with its body unchanged, and a new note `10-semantic/entities/<slug>.md` holds the name and the alias
- Proof: `test_storage_port__entity_aliases__alias_written_to_the_note`
