# Proposal: add-bearer-tokens

## Why

Today any caller that reaches pv-memory's port can call its tools; a client is identified only by the name it claims, or by a per-client `credential_ref` token that also overrides that name. Deployments reach pv-memory through a gateway (an MCP portal that handles the user's sign-in and sends one bearer token per server) or directly, as pv-icloud and pv-grocy are reached. pv-memory needs the same model: every tool call authenticated with a bearer token, while the client still says who it is, and the token limits which client names it may say. This is Phase 2's second slice; the first, `add-memory-write-path`, is archived.

## What Changes

- **Every HTTP request is authenticated, except the health check.** A request to the MCP endpoint without `Authorization: Bearer <token>`, with another scheme, or with a token no entry matches gets HTTP 401 and no tool runs. pv-memory does not handle OAuth: a gateway that signs users in does that, and sends pv-memory a bearer token.
- **Tokens carry an allow list of client names.** The server config file lists tokens, each with a label, the SHA-256 of the token and the client names it allows. The client still names itself in `memory_context`; a call whose token does not allow the client it claims, or the client a handle was minted for, is refused with an agent-readable refusal naming the rule and the names the token allows. One gateway per client is a token listing one name; a shared gateway is a token listing several.
- **A server config file outside the store,** as pv-icloud and pv-grocy have: `config/pv-memory.yaml`, or the path in `PV_MEMORY_CONFIG`. It is per deployment and git-ignored; `config/pv-memory.example.yaml` is the template. It holds only hashes, so it is not secret. The server refuses to start without at least one valid token.
- **`GET /healthz`** answers `{"status": "ok"}` without authentication, for container health checks.
- **`pv-memory hash-token`** prints a new random token and its SHA-256, without starting the server.
- **BREAKING:** `credential_ref` leaves the scopes config, with its secrets in the environment and the rule that a credential decides the client. Deployments that set it move the token into the config file. The template stopped using it in `add-memory-write-path`.
- **BREAKING (settings only):** `PV_MEMORY_TOKEN_ISSUER` and `PV_MEMORY_TOKEN_AUDIENCE`, never read, leave `.env.example`; OAuth validation inside pv-memory is dropped from the plan.
- **ADR-020 (decided 2026-12-08):** bearer tokens with client allow lists; no OAuth in pv-memory. It supersedes ADR-006's rule that a credential decides the client; ADR-006's other parts stand (a client names itself, and the server enforces every scope).

## Placement and scope

Second of three Phase 2 slices, replacing the outline `add-client-scopes` (renamed for what it now does, decided 2026-12-08). Out of scope:
- **Task scopes** (narrower, expiring handles for sub-agents): dropped from this slice by the user's decision on 2026-12-08; they can come back later if wanted.
- **OAuth 2.1 validation in pv-memory:** not planned (ADR-020).
- Per-token grants beyond the client list (pv-icloud's write grants, rate limits): the client's scope already sets what it may write.

## Capabilities

### New Capabilities
- `access`: authenticating every HTTP request with a bearer token from the server config file, the token file's format and validation, the health endpoint and the token generation command.

### Modified Capabilities
- `scopes`: client identity becomes the claimed name checked against the token's allow list, replacing the credential that decides the client; handles follow the same check; the `credential_ref` requirement is removed.

## Impact

- **Code:** a new core module for the token table and the allow-list check (replacing `core/identity.py`'s credential resolution); an ASGI middleware and the `/healthz` route in `adapters/mcp_server.py`; the server config loader; `pv-memory hash-token` in `adapters/cli.py`; the rules engine's vocabulary (`token_allows_client` replaces `credential_required` and `unknown_credential`).
- **Schemas:** `config.schema.json` loses `credential_ref` and gains the server config file's definition. `tools.v1.json` is unchanged.
- **Deploy:** the example compose file mounts the config file read-only into the server and adds a health check; `.env.example` gains `PV_MEMORY_CONFIG` and loses the token settings.
- **Docs:** the design doc's security table and client integration, the setup guide, ADR-020 in `docs/decisions/README.md`, and `SPEC.md`'s Phase 2 slice list.
- **Dependencies:** none new.
- **Depends on:** `add-memory-write-path`, archived 2026-12-08.
