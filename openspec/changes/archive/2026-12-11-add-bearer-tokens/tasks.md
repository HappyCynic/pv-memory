# Tasks: add-bearer-tokens

Each task is done when its named tests exist and pass, ruff is clean, and mypy passes for the modules it touches.

## 1. Token configuration

- [x] 1.1 Add the `server` definition to `schemas/config.schema.json` (`tokens`: `label`, `sha256` as 64 lowercase hex, non-empty `clients` matching the client-name pattern), and `config/pv-memory.example.yaml` with a placeholder hash and example clients; git-ignore `config/pv-memory.yaml`. Add `core/access.py` that loads the file from `PV_MEMORY_CONFIG` (default `config/pv-memory.yaml`), validates it (schema, duplicate labels and hashes, at least one token) and builds the token table with constant-time lookup. Tests: `test_access__token_configuration__*`, `test_records__shipped_content__templates_conform` (the example file validates).
- [x] 1.2 Add `pv-memory hash-token` to `adapters/cli.py`, printing `token:` and `sha256:` without reading any config. Test: `test_access__token_generation_command__generate_a_token`.

## 2. Authentication and identity

- [x] 2.1 Add the bearer middleware and the `GET /healthz` route to `adapters/mcp_server.py`: 401 with `{"error": "unauthorized"}` and `WWW-Authenticate: Bearer realm="pv-memory"` for a missing, malformed or unknown token; the matched token's allowed clients bound per request; `main()` loads the config before opening the stores, refuses to start on a config problem, reports tokens listing unknown clients, and serves the wrapped app. Tests: `test_access__bearer_token_authentication__*`, `test_access__health_endpoint__unauthenticated_health_check`, `test_core_architecture__thin_front_ends__*`.
- [x] 2.2 Replace credential resolution in `core/identity.py` with the allow-list check: `token_allows_client` joins the closed vocabulary and `credential_required` and `unknown_credential` leave it; tool handlers pass the token's allowed clients with the claimed or handle client; a call with no bound token is refused. Forbid `credential_ref` in the scopes schema. Rewrite `tests/test_scopes.py` for the new requirements and remove the credential tests. Tests: `test_scopes__claimed_client_allowed_by_the_token__*`, `test_scopes__handles_follow_the_token__borrowed_handle_refused`, `test_scopes__write_scope__*`, `test_core_architecture__closed_check_vocabulary__*`, `test_records__config_validation__*`.
- [x] 2.3 Bind a test token in the server tests (`tests/test_server.py`, the contract tests that call tools) so every existing tool test runs through the allow-list check, and extend the no-secret test to tokens and hashes in the journal, ledger, activity record, refusals and log. Tests: `test_access__bearer_token_authentication__tokens_never_logged`, the full suite.

## 3. Deployment and documentation

- [x] 3.1 Update the example compose file (mount `../config/pv-memory.yaml` read-only into the server, a health check against `/healthz` using Python), `.env.example` (`PV_MEMORY_CONFIG`; remove `PV_MEMORY_TOKEN_ISSUER`, `PV_MEMORY_TOKEN_AUDIENCE` and the credential lines), the setup guide (tokens, `hash-token`, one gateway per client or a shared one), the template scopes text, and the design doc (security table, client integration, identity per ADR-020). Record ADR-020 in `docs/decisions/README.md` and mark the superseded part of ADR-006. Tests: `test_deploy__example_compose__*`, `test_core_architecture__server_configuration__*`.

## 4. Verification

- [x] 4.1 End to end against the local Docker deployment with a synthetic vault: a request without a token and one with an unknown token get 401; `/healthz` answers without a token; Claude Code connected with a token allowing `claude-code` reads and writes; the same token claiming `claude` is refused with `token_allows_client`. Read the data volume only from inside the containers. Record the results in this change folder.

## Workflow follow-up

- `SPEC.md` renamed slice 2 to `add-bearer-tokens` and noted task scopes and OAuth dropped (done in task 3.1).
- The Phase 2 gate is measured after `add-client-integrations`.
- Archive with `/opsx:archive` when the tasks pass.
