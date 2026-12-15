# Spec Delta: storage-port

## ADDED Requirements

### Requirement: Inbox collection
THE SYSTEM SHALL return the core store's inbox notes through the port's canonical reads as records of type `inbox_note`, each with an id derived from its location in the store, its text as the body and its revision, and SHALL give pv-memory only the `ingested` field to set on them; every other field and the text belong to the user.

#### Scenario: Ingested is the only machine field
- **WHEN** a changeset sets `ingested: true` on an inbox note and another tries to change its body
- **THEN** the first applies and the second is refused naming the body
- Proof: `test_storage_port__inbox_collection__ingested_is_the_only_machine_field`

### Requirement: Views installed through a changeset
WHERE a backend ships views and its deployment setting opts in, THE SYSTEM SHALL report which shipped views the store lacks and SHALL install them only as part of an applied changeset, never replacing a view file the store already holds; WHERE the backend ships none or the setting is off, it SHALL report none missing.

#### Scenario: Off by default
- **WHEN** a backend that ships views opens a store without the opt-in setting
- **THEN** it reports no missing views
- Proof: `test_storage_port__views_installed_through_a_changeset__off_by_default`
