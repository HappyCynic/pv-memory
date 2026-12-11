# core-architecture Specification

## Purpose
Core decides and front ends act. Only core and storage read or write stores or build records, front ends are thin calls into core, and every gate goes through the one rules engine with its closed check vocabulary.

## Requirements

### Requirement: Thin front ends
THE SYSTEM SHALL confine store access and record construction to `pv_memory.core` and `pv_memory.storage`. Adapters and jobs call core; they never parse a native format, open store files or build records.

#### Scenario: Adapter parses YAML
- **WHEN** a module under `adapters/` or `jobs/` imports `yaml` or `frontmatter`, or opens a file directly
- **THEN** the architecture test fails and names the module
- Proof: `test_core_architecture__thin_front_ends__adapter_yaml_import_fails`

### Requirement: Closed check vocabulary
THE SYSTEM SHALL evaluate every gate through one rules engine whose checks come from a closed enumeration, each returning pass, warn, block or override-recorded.

#### Scenario: Unknown check rejected
- **WHEN** a gate references a check name outside the enumeration
- **THEN** the engine raises at configuration time, not at request time
- Proof: `test_core_architecture__closed_check_vocabulary__unknown_check_rejected`

### Requirement: Agent-readable refusals
WHEN the system refuses a tool call, THE SYSTEM SHALL return the rule or scope that refused it, what the client may do instead, and an instruction to report rather than work around the limit.

#### Scenario: Write tool before Phase 2
- **WHEN** a client calls a tool before its phase is enabled: `memory_remember` in Phase 1, or `memory_forget` in Phase 2
- **THEN** the result names rule `phase_not_enabled`, suggests what the client may use instead, and says not to retry through other tools
- Proof: `test_core_architecture__agent_readable_refusals__write_tool_before_phase2`

#### Scenario: Write refusal names the scope
- **WHEN** a write is refused by the client's scope
- **THEN** the result names rule `scope_allows`, the client, and the record kinds its scope allows, and says to report the limit to the user
- Proof: `test_core_architecture__agent_readable_refusals__write_refusal_names_the_scope`

### Requirement: Server configuration
THE SYSTEM SHALL open the core store named by `PV_MEMORY_CORE_STORE` (default `/data/stores/mem-core`) and, when set, the episodes store named by `PV_MEMORY_EPISODES_STORE`, read the shared index and journal in `PV_MEMORY_DATA_DIR`, and bring the core store's part of the index up to date once at startup.

#### Scenario: Stores from settings
- **WHEN** the server starts with `PV_MEMORY_CORE_STORE` naming a template vault and an empty data directory
- **THEN** a recall through it finds a record from that vault, and the index and journal files exist in the data directory
- Proof: `test_core_architecture__server_configuration__stores_from_settings`

### Requirement: One writer
THE SYSTEM SHALL write stores only from the flusher in the scheduler process; the MCP server and the watcher SHALL write only the write-ahead log, the index and the journal, and the architecture test SHALL fail if any other module writes a store.

#### Scenario: Server never writes a store
- **WHEN** the architecture test scans the server's tool handlers and the watcher
- **THEN** none of them calls the port's write half or the system store's commit
- Proof: `test_core_architecture__one_writer__server_never_writes_a_store`
