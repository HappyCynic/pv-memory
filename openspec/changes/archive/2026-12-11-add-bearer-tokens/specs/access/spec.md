# Spec Delta: access

## Purpose
Access says which HTTP requests reach pv-memory at all. Every request except the health check carries a bearer token that the deployment configured, held as a SHA-256 hash in a server config file outside the store; pv-memory never handles OAuth, which a gateway in front may do. The token also limits which client names a call may claim (see scopes).

## ADDED Requirements

### Requirement: Bearer token authentication
WHEN an HTTP request other than `GET /healthz` arrives, THE SYSTEM SHALL require `Authorization: Bearer <token>`, hash the token with SHA-256 and compare it in constant time against every configured hash; WHEN the header is missing, uses another scheme, carries an empty token or a token no entry matches, THE SYSTEM SHALL answer HTTP 401 with body `{"error": "unauthorized"}` and `WWW-Authenticate: Bearer realm="pv-memory"`, and run no tool.

#### Scenario: No token
- **WHEN** a client calls `tools/list` without an `Authorization` header
- **THEN** the response is HTTP 401 and no tool runs
- Proof: `test_access__bearer_token_authentication__no_token`

#### Scenario: Wrong scheme or unknown token
- **WHEN** a client sends `Authorization: Basic abc`, or a bearer token whose hash matches no entry
- **THEN** the response is HTTP 401
- Proof: `test_access__bearer_token_authentication__wrong_scheme_or_unknown_token`

#### Scenario: Configured token accepted
- **WHEN** a client sends a bearer token whose hash is configured and calls `memory_context` as a client the token allows
- **THEN** the call runs and returns a handle
- Proof: `test_access__bearer_token_authentication__configured_token_accepted`

#### Scenario: Tokens never logged
- **WHEN** any request presents a token, accepted or not
- **THEN** neither the server log, the journal, the ledger, the activity record nor any refusal contains the token or its hash
- Proof: `test_access__bearer_token_authentication__tokens_never_logged`

### Requirement: Token configuration
THE SYSTEM SHALL read its tokens from the server config file named by `PV_MEMORY_CONFIG` (default `config/pv-memory.yaml`), outside every store, where each token has a unique `label`, a `sha256` of 64 hex digits and a non-empty `clients` list; WHEN the file is missing, invalid, or lists no token, THE SYSTEM SHALL refuse to start and name the problem; WHEN a token lists a client the scopes config does not define, THE SYSTEM SHALL report it by label and client name at startup.

#### Scenario: Missing file refused
- **WHEN** the server starts and the config file does not exist
- **THEN** it exits naming the path it looked for, before serving any request
- Proof: `test_access__token_configuration__missing_file_refused`

#### Scenario: Invalid entry refused
- **WHEN** a token has a 63-digit hash, a duplicate label, or an empty `clients` list
- **THEN** the server refuses to start, naming the token's label and the field
- Proof: `test_access__token_configuration__invalid_entry_refused`

#### Scenario: Unknown client reported
- **WHEN** a token lists `copilot` and the scopes config has no `copilot`
- **THEN** startup reports the token's label and `copilot`, and calls claiming `copilot` are refused as for any unknown client
- Proof: `test_access__token_configuration__unknown_client_reported`

### Requirement: Health endpoint
THE SYSTEM SHALL answer `GET /healthz` without authentication with HTTP 200 and the body `{"status": "ok"}`, and SHALL NOT include anything about tokens, clients or memory in it.

#### Scenario: Unauthenticated health check
- **WHEN** `/healthz` is called with no token, or with an unknown token
- **THEN** the response is HTTP 200 with body exactly `{"status": "ok"}`
- Proof: `test_access__health_endpoint__unauthenticated_health_check`

### Requirement: Token generation command
THE SYSTEM SHALL provide `pv-memory hash-token`, which prints a new random token (32 random bytes, URL-safe base64) and its SHA-256 hex digest, and neither starts the server nor reads the config.

#### Scenario: Generate a token
- **WHEN** an operator runs `pv-memory hash-token`
- **THEN** it prints a `token:` line and a `sha256:` line whose value is the SHA-256 of that token
- Proof: `test_access__token_generation_command__generate_a_token`
