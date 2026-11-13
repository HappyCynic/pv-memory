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
