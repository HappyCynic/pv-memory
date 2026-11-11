# Delta for storage-port

## ADDED Requirements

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
