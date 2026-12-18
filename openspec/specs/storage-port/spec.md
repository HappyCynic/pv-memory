# storage-port Specification

## Purpose
The storage port is the only way core reaches stored memory. Each backend implements its read operations, declares a fixed capability profile, and refuses a store it cannot open; core stays backend-neutral and works with canonical records.

## Requirements

### Requirement: Backend selection
THE SYSTEM SHALL open each store with the backend named in server configuration (`PV_MEMORY_BACKEND`, or `--backend` on the CLI), defaulting to obsidian. WHEN the named backend is not available, THE SYSTEM SHALL refuse to open the store and name both the requested backend and the available ones.

#### Scenario: Default backend
- **WHEN** no backend is configured and a store is opened
- **THEN** it is opened with obsidian
- Proof: `test_storage_port__backend_selection__default_backend`

#### Scenario: Unknown backend refused
- **WHEN** a store is opened with backend `notion` and only obsidian is available
- **THEN** opening fails with a message naming `notion` and `obsidian`
- Proof: `test_storage_port__backend_selection__unknown_backend_refused`

### Requirement: Canonical reads
THE SYSTEM SHALL return records, config blocks and the schema stamp through the port in canonical form: flat fields, links as record ids and the body as CommonMark, with no native syntax of the backend.

#### Scenario: Links arrive as ids
- **WHEN** core reads the semantic records of a store through the port
- **THEN** every link field holds a record id, and no field value carries backend link syntax
- Proof: `test_storage_port__canonical_reads__links_arrive_as_ids`

#### Scenario: Config by name
- **WHEN** core reads config `scopes` through the port
- **THEN** it receives a mapping with a `clients` key, whatever form the backend stores it in
- Proof: `test_storage_port__canonical_reads__config_by_name`

### Requirement: Capability profile
Every backend SHALL declare one value for each capability in the profile: history, properties, append, change_feed, proposals, purge, generated_regions, attachments, views, residency and writes. The test suite SHALL verify each declaration; the runtime trusts it.

#### Scenario: Profile complete
- **WHEN** the conformance tests read the profile of each available backend
- **THEN** it has exactly the eleven capabilities, each with a value from that capability's allowed set
- Proof: `test_storage_port__capability_profile__profile_complete`

### Requirement: Backend-neutral core
Core SHALL be free of backend code: modules under `pv_memory.core` reach storage only through the port and backend selection, and never import a backend package or a native-format parser. The architecture test SHALL verify this at build time.

#### Scenario: Core imports a backend
- **WHEN** a module under `core/` imports from `pv_memory.storage.backends.<name>` or imports `yaml`
- **THEN** the architecture test fails and names the module
- Proof: `test_storage_port__backend_neutral_core__core_imports_no_backend_package`

### Requirement: Fetch
THE SYSTEM SHALL let core bring a store up to date with its backend's sync through the port (`fetch()`), and return one arrival per change the backend saw, with the change's revision and the time it was made. The first fetch of a store opened in a process MAY only set a baseline and return nothing.

#### Scenario: Arrivals after a remote change
- **GIVEN** a store fetched once
- **WHEN** a change lands in the backend's sync and the store is fetched again
- **THEN** the fetch returns one arrival naming the change's revision, with a time no later than the fetch
- Proof: `test_storage_port__fetch__arrivals_after_a_remote_change`

### Requirement: Single-record reads
THE SYSTEM SHALL return one canonical record and its current revision by record id through the port, and report an unknown id as not found rather than an error in the backend's terms.

#### Scenario: Unknown id
- **WHEN** core reads id `clm-UNKNOWN` through the port
- **THEN** the port reports not found, naming the id
- Proof: `test_storage_port__single_record_reads__unknown_id`

### Requirement: Change feed
THE SYSTEM SHALL report edits made outside pv-memory since a cursor as canonical records with their revisions, and return a new cursor.

#### Scenario: Edit made in the app
- **GIVEN** a store and a cursor
- **WHEN** a claim's body is edited outside pv-memory and the change feed is read from that cursor
- **THEN** the feed returns that claim with a new revision and the edited body, and a later cursor returns nothing for it
- Proof: `test_storage_port__change_feed__edit_made_in_the_app`

### Requirement: Apply a changeset
THE SYSTEM SHALL write to a store only by applying a changeset through the port: a set of record creations and machine-owned field edits, each with the base revision the writer read, applied as one unit; WHEN any record's current revision differs from its base revision, THE SYSTEM SHALL report that record as stale and apply nothing from the changeset on a `writes: conditional` backend, and on a `writes: check_then_write` backend check each base before writing and report the stale records.

#### Scenario: Changeset applied
- **WHEN** a changeset creating two claims and setting one claim's `superseded_by` is applied with current base revisions
- **THEN** reading the store returns all three changes, each record with a new revision
- Proof: `test_storage_port__apply_a_changeset__changeset_applied`

#### Scenario: Stale base reported
- **WHEN** a changeset's edit carries a base revision older than the record's current one
- **THEN** the port reports that record as stale by id, and on a conditional backend no record in the changeset changes
- Proof: `test_storage_port__apply_a_changeset__stale_base_reported`

#### Scenario: Round trip
- **WHEN** each record in the template stores is encoded through the port and decoded again
- **THEN** the decoded record equals the original canonical record
- Proof: `test_storage_port__apply_a_changeset__round_trip`

### Requirement: Body text untouched
THE SYSTEM SHALL never change a record's body text, or any field outside the record's machine-owned fields, through a changeset; WHEN a changeset edits a field the record's collection gives to the user, THE SYSTEM SHALL refuse it naming the field.

#### Scenario: User field edit refused
- **WHEN** a changeset edits a pinned record's `statement`
- **THEN** the port refuses it naming `statement`, and the record is unchanged
- Proof: `test_storage_port__body_text_untouched__user_field_edit_refused`

### Requirement: Inbox collection
THE SYSTEM SHALL return the core store's inbox notes through the port's canonical reads as records of type `inbox_note`, each with the id pinned in the note or else one derived from its location in the store, its text as the body and its revision, and SHALL give pv-memory only the `ingested` and `id` fields to set on them; every other field and the text belong to the user.

#### Scenario: Ingested is the only machine field
- **WHEN** a changeset sets `ingested: true` on an inbox note and another tries to change its body
- **THEN** the first applies, pinning the note's id, and the second is refused naming the body
- Proof: `test_storage_port__inbox_collection__ingested_is_the_only_machine_field`

### Requirement: Views installed through a changeset
WHERE a backend ships views and its deployment setting opts in, THE SYSTEM SHALL report which shipped views the store lacks and SHALL install them only as part of an applied changeset, never replacing a view file the store already holds; WHERE the backend ships none or the setting is off, it SHALL report none missing.

#### Scenario: Off by default
- **WHEN** a backend that ships views opens a store without the opt-in setting
- **THEN** it reports no missing views
- Proof: `test_storage_port__views_installed_through_a_changeset__off_by_default`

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

### Requirement: Entity aliases machine-written on approval
THE SYSTEM SHALL list `aliases` as the one machine-owned field of an entity record, written only by an approved alias verdict, and SHALL create an entity note when the approved entity has none.

#### Scenario: Alias written to the note
- **WHEN** an approved alias is flushed for an entity with a note, and for one without
- **THEN** the existing note's front matter gains the alias with its body unchanged, and a new note `10-semantic/entities/<slug>.md` holds the name and the alias
- Proof: `test_storage_port__entity_aliases__alias_written_to_the_note`
