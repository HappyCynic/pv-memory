# Spec Delta: scopes

## Purpose
Scopes say who a caller is and what it may do. A client self-identifies by name unless the deployment gives it a credential; either way, the server enforces the client's scope from the deployment's scopes config on every call, and special-cases no client.

## ADDED Requirements

### Requirement: Client identity
THE SYSTEM SHALL identify each call's client by the bearer credential it presents when that credential is one a scope names, and otherwise by the client name the call claims; WHEN a call claims a client whose scope names a credential and does not present that credential, THE SYSTEM SHALL refuse it; WHEN a call presents a bearer credential no scope names, THE SYSTEM SHALL refuse it.

#### Scenario: Self-identified client
- **GIVEN** a scope for `gemini` that names no credential
- **WHEN** a call without a credential claims `gemini`
- **THEN** it acts as `gemini`, and its writes are attributed to `gemini`
- Proof: `test_scopes__client_identity__self_identified_client`

#### Scenario: Credential required when configured
- **GIVEN** a scope for `claude` that names a credential
- **WHEN** a call without that credential claims `claude`
- **THEN** it is refused with rule `credential_required`, naming the client, and nothing is read or written
- Proof: `test_scopes__client_identity__credential_required_when_configured`

#### Scenario: Credential decides the client
- **WHEN** a call presents `muse`'s credential and claims `claude`
- **THEN** it acts as `muse`, under `muse`'s scope
- Proof: `test_scopes__client_identity__credential_decides_the_client`

#### Scenario: Unknown credential refused
- **WHEN** a call presents a bearer credential that no scope names
- **THEN** it is refused with rule `unknown_credential`
- Proof: `test_scopes__client_identity__unknown_credential_refused`

#### Scenario: Credentials never logged
- **WHEN** any call presents a credential
- **THEN** neither the journal, the ledger, the activity record nor the server log contains it
- Proof: `test_scopes__client_identity__credentials_never_logged`

### Requirement: Handles follow identity
WHEN a call carries a handle, THE SYSTEM SHALL act as the client the handle was minted for and SHALL refuse the call when that client's scope names a credential the call does not present, so a handle never lends one client's scope to another.

#### Scenario: Borrowed handle refused
- **GIVEN** a handle minted by `memory_context` for `claude`, whose scope names a credential
- **WHEN** a call without that credential uses the handle
- **THEN** it is refused with rule `credential_required`
- Proof: `test_scopes__handles_follow_identity__borrowed_handle_refused`

### Requirement: Write scope
THE SYSTEM SHALL let a client write only the record kinds its scope's `may_write` lists, in the way its `write_mode` sets (`direct`, `quarantine` or `none`), and record verdicts only when its scope has `verdicts: true`; THE SYSTEM SHALL apply the same rules to every client name, with no client or client plan special-cased.

#### Scenario: Read-only client refused
- **GIVEN** a deployment that sets `chatgpt` to `write_mode: none`
- **WHEN** `chatgpt` calls `memory_remember`
- **THEN** it is refused with rule `scope_allows`, saying the client is read-only here and suggesting the Memory candidates block from its instructions
- Proof: `test_scopes__write_scope__read_only_client_refused`

#### Scenario: Any client may be read-only
- **GIVEN** a deployment that sets `claude` to `write_mode: none` and `chatgpt` to `direct`
- **WHEN** each remembers a user-stated claim
- **THEN** `claude` is refused and `chatgpt`'s claim is stored
- Proof: `test_scopes__write_scope__any_client_may_be_read_only`

#### Scenario: Unknown client refused
- **WHEN** a call claims a client name the scopes config does not define
- **THEN** it is refused with rule `scope_allows`, listing the configured client names
- Proof: `test_scopes__write_scope__unknown_client_refused`

### Requirement: Credentials stay outside the store
THE SYSTEM SHALL read each credential from the server secret that the scope's `credential_ref` names, never from store content; WHEN a scope names a credential whose secret is missing or empty, THE SYSTEM SHALL refuse every call claiming that client and report the missing secret by its name at startup.

#### Scenario: Missing secret reported
- **WHEN** the server starts with a scope naming `PV_MEMORY_TOKEN_CLAUDE` and no such secret set
- **THEN** startup reports the missing secret by name, and calls claiming `claude` are refused with rule `credential_required`
- Proof: `test_scopes__credentials_stay_outside_the_store__missing_secret_reported`
