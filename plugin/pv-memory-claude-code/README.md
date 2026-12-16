# pv-memory plugin for Claude Code

Bundles the `pv-memory-protocol` skill with two hooks, adapted from kanbanr's Claude Code integration:

- **SessionStart** adds context telling Claude to call `memory_context` first, as this Claude Code client.
- **Stop** blocks a stop once when the last user turn looks durable and no memory write followed it. It respects `stop_hook_active`, so it never loops.

## Install

1. Connect the server first, with a bearer token that allows this client's name (see `docs/clients.md`). Keep the URL and token out of any repo:

   ```bash
   claude mcp add --transport http pv-memory <server URL>/mcp --header "Authorization: Bearer <token>"
   ```

2. Install the plugin from this repository's marketplace (`.claude-plugin/marketplace.json` at the repo root). `<owner>/<repo>` is the GitHub repository you use, or a local path to your clone starting with `./`:

   ```text
   /plugin install pv-memory --marketplace <owner>/<repo>
   ```

   On older Claude Code versions, add the marketplace first, then install:

   ```text
   /plugin marketplace add <owner>/<repo>
   /plugin install pv-memory@pv-memory
   ```

3. If this Claude Code client is not named `claude-code` in your deployment's scopes, set `PV_MEMORY_CLIENT` to its name (see [Client name](#client-name)) before starting a session. Otherwise the first `memory_context` call is refused with `token_allows_client`.

## Client name

The hooks tell Claude to call `memory_context` as `claude-code`. To use another name, for example a second, work-only Claude Code client, set `PV_MEMORY_CLIENT` in that environment. The name must be a client in the deployment's scopes config, and the bearer token must allow it.

## Development

`uv run pytest tests/test_claude_code_plugin.py` runs both hooks the way Claude Code does. `claude plugin validate .` checks the marketplace and the plugin.
