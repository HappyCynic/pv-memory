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
