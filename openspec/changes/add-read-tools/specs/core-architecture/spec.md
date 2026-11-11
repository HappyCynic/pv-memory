# Delta for core-architecture

## ADDED Requirements

### Requirement: Agent-readable refusals
WHEN the system refuses a tool call, THE SYSTEM SHALL return the rule or scope that refused it, what the client may do instead, and an instruction to report rather than work around the limit.

#### Scenario: Write tool before Phase 2
- **WHEN** a client calls `memory_remember` in Phase 1
- **THEN** the result names rule `phase_not_enabled`, suggests `memory_recall`, and says not to retry through other tools
- Proof: `test_core_architecture__agent_readable_refusals__write_tool_before_phase2`
