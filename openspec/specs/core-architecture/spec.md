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
- **WHEN** a client calls `memory_remember` in Phase 1
- **THEN** the result names rule `phase_not_enabled`, suggests `memory_recall`, and says not to retry through other tools
- Proof: `test_core_architecture__agent_readable_refusals__write_tool_before_phase2`

### Requirement: Server configuration
THE SYSTEM SHALL open the core store named by `PV_MEMORY_CORE_STORE` (default `/data/stores/mem-core`) and, when set, the episodes store named by `PV_MEMORY_EPISODES_STORE`, read the shared index and journal in `PV_MEMORY_DATA_DIR`, and bring the core store's part of the index up to date once at startup.

#### Scenario: Stores from settings
- **WHEN** the server starts with `PV_MEMORY_CORE_STORE` naming a template vault and an empty data directory
- **THEN** a recall through it finds a record from that vault, and the index and journal files exist in the data directory
- Proof: `test_core_architecture__server_configuration__stores_from_settings`
