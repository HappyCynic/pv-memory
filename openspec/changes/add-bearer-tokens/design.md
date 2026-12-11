# Design: add-bearer-tokens

## Context

See proposal.md for why. The state this design starts from (after `add-memory-write-path`):

- `core/identity.py` resolves a call's client from the claimed name and an optional bearer value: a value matching a scope's `credential_ref` secret decides the client, and a scope with a credential refuses calls without it (`credential_required`, `unknown_credential`). Most deployments set no credential, so in practice any caller that reaches the port can call any tool.
- The adapter reads the `Authorization` header from the SDK's request context per tool call. There is no HTTP middleware and no `/healthz` route; `main()` calls `mcp.run(transport="streamable-http", ...)`.
- The sibling servers pv-icloud and pv-grocy authenticate with a bearer middleware over a token table in a server config file (`config/<server>.yaml`, path from `PV_<SERVER>_CONFIG`), SHA-256 hashes compared in constant time, `GET /healthz` exempt, and a `hash-token` command. Deployments put an MCP portal in front that signs users in and sends one bearer token per server.
- The front-end architecture test forbids `yaml` imports and file reads in `adapters/` and `jobs/`.

## Goals / Non-Goals

**Goals:**
- No unauthenticated tool call: every HTTP request but `/healthz` needs a configured bearer token.
- The client names itself, and the token's allow list bounds the names it may use, so one-gateway-per-client and shared-gateway deployments are both just token entries.
- The same operator experience as pv-icloud and pv-grocy: config file, hashes, `hash-token`, `/healthz`.

**Non-Goals:**
- OAuth 2.1 in pv-memory (ADR-020); a gateway does that.
- Task scopes (dropped from this slice, 2026-12-08).
- Per-token grants beyond `clients`; a client's scope already sets what it may write.
- Authenticating the scheduler: it serves no HTTP.

## Decisions

### 1. Authentication is HTTP middleware; the allow-list check is core's
An ASGI middleware wraps the Streamable HTTP app. For every HTTP request except `GET /healthz` it reads `Authorization`, hashes the bearer value and looks it up in the token table; on no match it answers 401 itself, so no MCP handler runs. On a match it binds the token's label and allowed clients in a context variable for the request.

Tool handlers pass those allowed clients, with the claimed client (or the handle's client), to core. Core checks them through the rules engine with a new check, `token_allows_client`, which replaces `credential_required` and `unknown_credential` in the closed vocabulary. A failure is a tool-level, agent-readable refusal (the token is valid; the name is not allowed for it), naming the client and the token's allowed names, never the token or its label.

A tool call that arrives with no bound token (outside the HTTP path, such as an in-process call) is refused the same way, so the server fails closed. Tests bind a token explicitly.

*Alternative considered:* the SDK's `TokenVerifier` and auth settings. Not chosen: they implement the OAuth protected-resource flow (issuer, resource metadata, scopes), which ADR-020 rules out, and would advertise OAuth metadata the deployment does not serve.

### 2. The token table and server config live in core
`core/access.py` loads and validates the server config file and builds the token table: the file is YAML, validated against a new `server` definition in `schemas/config.schema.json` (`tokens`: `label` unique, `sha256` 64 lowercase hex, `clients` non-empty names matching the scopes' client-name pattern), then checked for duplicate labels and hashes. Lookup hashes the presented token once and compares it with every entry using `hmac.compare_digest`, so timing does not depend on which entry matched. The adapter calls core to load it and holds the table; it never parses YAML itself (the front-end architecture test).

`PV_MEMORY_CONFIG` names the file, default `config/pv-memory.yaml` relative to the working directory (`/app` in the image). The file holds hashes only, so it is not secret, but it is per deployment and git-ignored; `config/pv-memory.example.yaml` is committed.

### 3. Startup fails closed
`pv-memory serve` loads the config before opening the stores. A missing file, a schema failure or an empty token list stops it with a message naming the path, and the token's label and field where there is one. After the stores open, a token listing a client the scopes config does not define is logged by label and client name; such a call is refused later as an unknown client, so a scopes edit can fix it without a restart.

### 4. Health and token generation
`GET /healthz` is a custom route returning `{"status": "ok"}`, exempt from the middleware, and says nothing about tokens, clients or memory. `pv-memory hash-token` prints `token:` (32 random bytes, URL-safe base64) and `sha256:` and touches no config.

### 5. `credential_ref` is removed, not deprecated
`credential_ref` was introduced and dropped from the template within `add-memory-write-path`, so no shipped template uses it. The scopes schema otherwise allows unknown fields, so it declares `credential_ref` as a forbidden property (`false`) with a description saying where tokens live now. A store that still sets it fails `vault-check` and store opening with `config_invalid`, naming the field, rather than silently losing a protection the operator expected. `core/identity.py`'s secret reading and `report_missing` go with it.

### 6. Deployment example
The example compose file mounts `../config/pv-memory.yaml` read-only into the server at `/app/config/pv-memory.yaml`, and adds a container health check against `/healthz` using the image's Python (the slim image has no curl). The scheduler needs no config file. `.env.example` gains `PV_MEMORY_CONFIG` and loses `PV_MEMORY_TOKEN_ISSUER` and `PV_MEMORY_TOKEN_AUDIENCE`.

## Risks / Trade-offs

- **A shared token can claim any client it lists** → accepted by design (ADR-020): a deployment that wants strong separation gives each client its own gateway and token. Writes stay attributed to the claimed client.
- **Anyone who can read the config file learns which clients each token allows** → it holds hashes, not tokens; the file is per deployment and kept off the vaults.
- **A lost or leaked token** → replacing it is an edit of the config file and a server restart; the label in logs shows which entry a request used (never the token).
- **In-process calls are refused** → tests and tools that call handlers directly must bind a token; this is the fail-closed behavior, and the architecture keeps every real call on the HTTP path.

## Migration Plan

- Generate a token per gateway with `pv-memory hash-token`, put each hash and its `clients` in `config/pv-memory.yaml`, mount it, and set the gateway (or client) to send the token.
- A deployment that set `credential_ref` moves each one into a token entry listing that client, and removes the field from `_system/scopes.md`.
- Rollback: revert to the previous image; it ignores the config file and accepts calls without tokens.

## Open Questions

- None. The user decided the model (bearer tokens with client allow lists, no OAuth, every tool call authenticated, config like pv-icloud and pv-grocy, no task scopes) on 2026-12-08.
