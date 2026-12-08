# Spec Delta: storage-port

## ADDED Requirements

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
