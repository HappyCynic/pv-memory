# Spec Delta: scopes

## REMOVED Requirements

### Requirement: Client identity
**Reason**: ADR-020 (2026-12-08): a bearer token no longer decides the client. Every call carries a token (see access), and the token's allow list limits the names a client may claim.
**Migration**: Replaced by "Claimed client allowed by the token". A scope's `credential_ref` moves to a token entry in the server config file whose `clients` lists that client.

### Requirement: Handles follow identity
**Reason**: Handles are now checked against the calling token's allow list instead of a per-client credential (ADR-020).
**Migration**: Replaced by "Handles follow the token".

### Requirement: Credentials stay outside the store
**Reason**: `credential_ref` and its secrets in the environment are removed; tokens live as SHA-256 hashes in the server config file (ADR-020).
**Migration**: Covered by access's "Token configuration".

## ADDED Requirements

### Requirement: Claimed client allowed by the token
THE SYSTEM SHALL take each call's client from the name it claims, never from its token; WHEN the call's token does not list the claimed client, THE SYSTEM SHALL refuse it with rule `token_allows_client`, naming the client and the clients the token allows, read and write nothing, and say to report it rather than retry under another name.

#### Scenario: Allowed client acts as itself
- **GIVEN** a token allowing `claude` and `chatgpt`
- **WHEN** a call with that token claims `chatgpt`
- **THEN** it acts as `chatgpt`, under `chatgpt`'s scope, and its writes are attributed to `chatgpt`
- Proof: `test_scopes__claimed_client_allowed_by_the_token__allowed_client_acts_as_itself`

#### Scenario: Client outside the token refused
- **GIVEN** a token allowing only `claude-code`
- **WHEN** a call with that token claims `claude`
- **THEN** it is refused with rule `token_allows_client`, the refusal lists `claude-code`, and nothing is read or written
- Proof: `test_scopes__claimed_client_allowed_by_the_token__client_outside_the_token_refused`

#### Scenario: One token per client or one shared
- **GIVEN** one token per gateway, allowing one client each, and one shared token allowing three
- **WHEN** each token's clients call `memory_context`
- **THEN** every call within its token's list succeeds, and the same client through a token that does not list it is refused
- Proof: `test_scopes__claimed_client_allowed_by_the_token__one_token_per_client_or_one_shared`

### Requirement: Handles follow the token
WHEN a call carries a handle, THE SYSTEM SHALL act as the client the handle was minted for and SHALL refuse the call with rule `token_allows_client` when the call's token does not list that client, so a handle never lends one client's scope to a token that does not allow it.

#### Scenario: Borrowed handle refused
- **GIVEN** a handle minted by `memory_context` for `claude` through a token that allows `claude`
- **WHEN** a call with a token that allows only `muse` uses the handle
- **THEN** it is refused with rule `token_allows_client`
- Proof: `test_scopes__handles_follow_the_token__borrowed_handle_refused`
