# End-to-end results (task 4.1)

Run 2026-12-11 against a local Docker deployment (Docker Desktop on macOS) in files mode, with synthetic vaults copied
from `vault-templates/`, no `.env`, and a server config file holding two tokens generated with `pv-memory hash-token`:
`e2e-laptop` allowing `claude-code`, and `e2e-shared` allowing `claude` and `chatgpt`. The data volume was read only
from inside the containers.

## HTTP checks (curl)

| Request | Result |
| --- | --- |
| `tools/list` with no `Authorization` header | 401 `{"error": "unauthorized"}` |
| `tools/list` with an unknown bearer token | 401 |
| `GET /healthz` with no token | 200 `{"status":"ok"}` |
| `tools/list` with the `e2e-laptop` token | 200, the contract's tools |
| `memory_context` as `claude` with the `e2e-laptop` token | Refused: `token_allows_client`, allowed `["claude-code"]` |
| `memory_context` as `claude-code` with the `e2e-laptop` token | A handle |

## From Claude Code

A separate Claude Code session connected with `--header "Authorization: Bearer <e2e-laptop token>"`:

1. `memory_context` as `claude-code` returned a handle.
2. `memory_remember` stored "Jane works at Acme Corp" as a semantic claim, `pending_commit`.
3. `memory_recall` returned it before the flush, marked `pending_commit`.
4. `memory_context` as `claude` was refused with `token_allows_client`, listing only `claude-code`; the session did
   not retry under another name.

Inside the containers: the operation was logged for client `claude-code` under scope `sc-claude-code`, and the handle
belongs to `claude-code`. The flusher committed it a minute later, and the claim's file in the vault has
`source_client: claude-code`. Neither token appeared in the server or scheduler logs, the write-ahead log or the
journal.

All passed.
