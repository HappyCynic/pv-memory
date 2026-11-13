# Delta for storage-port

## ADDED Requirements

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
