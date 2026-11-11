# pv-memory plugin for Claude Code (Phase 2)

Bundles the `pv-memory-protocol` skill with two hooks, adapted from kanbanr's Claude Code integration:

- **SessionStart** adds context telling Claude to call `memory_context` first.
- **Stop** blocks a stop once when the last user turn looks durable and no memory write followed it. It respects `stop_hook_active`, so it never loops.

Connect the server first, keeping the URL out of this repo: `claude mcp add --transport http pv-memory <server URL>`. Then install this folder as a local plugin; see the Claude Code plugin docs at https://code.claude.com/docs/en/plugins for the current install commands.
