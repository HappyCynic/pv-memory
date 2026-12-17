# scopes Specification

## Purpose
Scopes say who a caller is and what it may do. A client names itself on every call, and the call's bearer token must allow that name (ADR-020); the server then enforces the client's scope from the deployment's scopes config on every call, and special-cases no client.

## Requirements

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

### Requirement: Claimed client allowed by the token
THE SYSTEM SHALL take each call's client from the name it claims, never from its token; WHEN the call's token does not list the claimed client, THE SYSTEM SHALL refuse it with rule `token_allows_client`, naming the client and the clients the token allows, read and write nothing, and say to use the token's one allowed name when it allows exactly one, or to ask the user which allowed name applies when it allows several.

#### Scenario: Allowed client acts as itself
- **GIVEN** a token allowing `claude` and `chatgpt`
- **WHEN** a call with that token claims `chatgpt`
- **THEN** it acts as `chatgpt`, under `chatgpt`'s scope, and its writes are attributed to `chatgpt`
- Proof: `test_scopes__claimed_client_allowed_by_the_token__allowed_client_acts_as_itself`

#### Scenario: Client outside the token refused
- **GIVEN** a token allowing only `claude-code`
- **WHEN** a call with that token claims `claude`
- **THEN** it is refused with rule `token_allows_client`, the refusal lists `claude-code` and says to call again with client `claude-code`, and nothing is read or written
- Proof: `test_scopes__claimed_client_allowed_by_the_token__client_outside_the_token_refused`

#### Scenario: Several names refusal asks the user
- **GIVEN** a token allowing `claude` and `claude-work`
- **WHEN** a call with that token claims `claude-code`
- **THEN** the refusal says to ask the user which of those names applies and not to guess
- Proof: `test_scopes__claimed_client_allowed_by_the_token__several_names_refusal_asks_user`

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
