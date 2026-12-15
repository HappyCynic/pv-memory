# Spec Delta: client-connections

## Purpose
Documents how a user connects each client to their own deployment, with no deployment's hosts, tokens or server names in the repo.

## ADDED Requirements

### Requirement: Claude connection guide
THE SYSTEM SHALL ship a client guide that tells the user how to add pv-memory to Claude as a custom connector: the deployment's `/mcp` URL reached through the user's own gateway or proxy, a bearer token sent as an `Authorization: Bearer` header, a client name the token allows that the agent uses when calling `memory_context`, and where to paste that client's generated instructions (`memory://instructions/<client>` or `pv-memory instructions`); it SHALL contain no real hostname, URL or token.

#### Scenario: Guide covers Claude
- **WHEN** the client guide is read
- **THEN** its Claude section names the custom connector, the `Authorization: Bearer` header, the client name, `memory://instructions/<client>` and the onboarding prompt
- Proof: `test_client_connections__claude_connection_guide__guide_covers_claude`

#### Scenario: Nothing deployment-specific
- **WHEN** the guide is scanned for URLs and token-like strings
- **THEN** it holds only placeholder hosts (such as `memory.example.com` or `127.0.0.1`) and placeholder tokens
- Proof: `test_client_connections__claude_connection_guide__nothing_deployment_specific`
