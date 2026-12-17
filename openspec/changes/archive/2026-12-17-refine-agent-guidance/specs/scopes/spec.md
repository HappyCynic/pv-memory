# Spec Delta: scopes

## MODIFIED Requirements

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
