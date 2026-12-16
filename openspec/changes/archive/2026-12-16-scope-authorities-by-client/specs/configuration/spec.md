# Spec Delta: configuration

## ADDED Requirements

### Requirement: Domain clients are configured clients
WHEN a configuration change leaves an authority domain's `clients` naming a client the scopes config does not define, THE SYSTEM SHALL refuse it under `config_invalid`, naming the domain's `clients` path and the clients that are defined.

#### Scenario: Unknown client refused
- **WHEN** a proposal scopes a domain to `claude-wrok`
- **THEN** it is refused under `config_invalid`, naming `authorities/domains/<domain>/clients`, and nothing is filed
- Proof: `test_configuration__domain_clients_are_configured_clients__unknown_client_refused`
