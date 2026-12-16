# Spec Delta: storage-port

## MODIFIED Requirements

### Requirement: Inbox collection
THE SYSTEM SHALL return the core store's inbox notes through the port's canonical reads as records of type `inbox_note`, each with the id pinned in the note or else one derived from its location in the store, its text as the body and its revision, and SHALL give pv-memory only the `ingested` and `id` fields to set on them; every other field and the text belong to the user.

#### Scenario: Ingested is the only machine field
- **WHEN** a changeset sets `ingested: true` on an inbox note and another tries to change its body
- **THEN** the first applies, pinning the note's id, and the second is refused naming the body
- Proof: `test_storage_port__inbox_collection__ingested_is_the_only_machine_field`

## ADDED Requirements

### Requirement: Settled inbox notes archived
WHEN a changeset sets `ingested: true` on an inbox note that is not yet archived, THE SYSTEM SHALL move the note to the store's archive of settled inbox notes for the current year (in the obsidian backend, `_inbox/_settled/<year>/`), keeping its file name, its text and its pinned id, as part of the same changeset; and WHEN a note moves within the store, THE SYSTEM SHALL report it as changed, not deleted.

#### Scenario: Settled note moved to the archive
- **WHEN** a changeset settles a note in the inbox
- **THEN** the note is gone from the inbox, is in the year's archive with `ingested: true` and its pinned id, and the store still returns it under that id
- Proof: `test_storage_port__settled_inbox_notes_archived__settled_note_moved_to_the_archive`

#### Scenario: Move committed in encrypted mode
- **WHEN** the same changeset runs in encrypted mode
- **THEN** the pushed commit removes the note's old encrypted path and adds the new one
- Proof: `test_storage_port__settled_inbox_notes_archived__move_committed_in_encrypted_mode`

#### Scenario: A moved note is not a deletion
- **WHEN** the user moves an inbox note to another folder and the store reads its changes
- **THEN** the changes carry the note under its id and no tombstone for it
- Proof: `test_storage_port__settled_inbox_notes_archived__moved_note_is_not_a_deletion`
