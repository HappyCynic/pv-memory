# Spec Delta: core-architecture

## MODIFIED Requirements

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

## ADDED Requirements

### Requirement: One writer
THE SYSTEM SHALL write stores only from the flusher in the scheduler process; the MCP server and the watcher SHALL write only the write-ahead log, the index and the journal, and the architecture test SHALL fail if any other module writes a store.

#### Scenario: Server never writes a store
- **WHEN** the architecture test scans the server's tool handlers and the watcher
- **THEN** none of them calls the port's write half or the system store's commit
- Proof: `test_core_architecture__one_writer__server_never_writes_a_store`
