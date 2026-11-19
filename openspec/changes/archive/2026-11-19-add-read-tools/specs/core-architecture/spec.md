# Delta for core-architecture

## ADDED Requirements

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
