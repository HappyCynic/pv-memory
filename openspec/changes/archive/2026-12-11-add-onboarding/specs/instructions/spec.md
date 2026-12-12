# Spec Delta: instructions

## MODIFIED Requirements

### Requirement: Generated from config
THE SYSTEM SHALL generate each client's account-level instructions from that client's scope and the authority registry, with no fixed instruction text: the client's name, write steps matching its write mode (or the read-only "Memory candidates" variant), a review step only when the scope allows verdicts, each domain routed to the master the registry names, and a built-in memory step matching the scope's `built_in_memory` setting, read as `keep_out` when absent.

#### Scenario: Masters come from the registry
- **WHEN** instructions are generated for a client while the registry maps calendar and contacts to pim-server and pantry to pantry-server
- **THEN** the text routes those domains to those servers and names the client in the memory_context step
- Proof: `test_instructions__generated_from_config__masters_come_from_registry`

#### Scenario: Read-only scope gets candidates variant
- **WHEN** instructions are generated for a client whose write mode is none
- **THEN** the text asks for a "Memory candidates" block and never mentions memory_remember
- Proof: `test_instructions__generated_from_config__read_only_scope_gets_candidates_variant`

#### Scenario: Verdict step follows scope
- **WHEN** instructions are generated for a client that may record verdicts and for one that may not
- **THEN** only the first mentions memory_verdict
- Proof: `test_instructions__generated_from_config__verdict_step_follows_scope`

#### Scenario: Unknown client refused
- **WHEN** instructions are requested for a client absent from the scopes config
- **THEN** the request is refused, naming the known clients
- Proof: `test_instructions__generated_from_config__unknown_client_refused`

#### Scenario: Template fits every client
- **WHEN** instructions are generated from the template store for each configured client
- **THEN** each fits that client's character budget
- Proof: `test_instructions__generated_from_config__template_vault_fits_every_client`

#### Scenario: Built-in memory follows scope
- **WHEN** instructions are generated for a client with `built_in_memory: keep_out`, one with the setting absent, and one with `built_in_memory: allowed`
- **THEN** the first two tell the client to keep personal facts out of its built-in memory, and the third has no such step and still names pv-memory as the system of record
- Proof: `test_instructions__generated_from_config__built_in_memory_follows_scope`

#### Scenario: Onboarding offered by clients that may configure
- **WHEN** instructions are generated for a client that may record verdicts and for one that may not
- **THEN** only the first tells the agent to offer the `onboarding` prompt, naming the client, when `memory_context` reports `onboarding: "pending"`
- Proof: `test_instructions__generated_from_config__onboarding_offered_by_clients_that_may_configure`
