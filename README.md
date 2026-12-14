# pv-memory

A memory system for LLM agents that forgets well. A notes app the user owns is the system of record, behind a pluggable storage port; Obsidian vaults are the first backend, synced by an outside service, through Git, or through Git encrypted in the Fit plugin's format, and Notion, Joplin, Logseq, OneNote, Anytype and AppFlowy are candidates. One MCP server exposes memory to Claude, ChatGPT, Gemini, Muse, Claude Code and other clients, and any existing MCP servers stay authoritative for their own domains. pv-memory is a community project: it ships a Docker image for any host, and each deployment keeps its own infrastructure in its own repo.

- **Deploy:** [`docs/quick-start.md`](docs/quick-start.md), then configure memory by conversation through the `onboarding` prompt
- **Connect clients:** [`docs/clients.md`](docs/clients.md) (Claude, Claude Code and the Claude Code plugin)
- **Design:** [`docs/design/pv-memory-design.md`](docs/design/pv-memory-design.md)
- **Runbook:** [`SPEC.md`](SPEC.md), five phases with measurable gates
- **Working agreement for Claude Code:** [`CLAUDE.md`](CLAUDE.md)
- **Credits:** design lineage section of the design doc, plus [`docs/lineage.md`](docs/lineage.md)

## Start with Claude Code

1. Open the repo in its dev container (`.devcontainer/`), or install the prerequisites yourself: Python 3.12, [uv](https://docs.astral.sh/uv/), Docker, Node (for the OpenSpec CLI and MCP Inspector) and Claude Code.
2. Put this folder in a private GitHub repo and open it in Claude Code.
3. Run `npm install -g @fission-ai/openspec` and `openspec init`, choosing Claude Code. Keep the existing `openspec/changes/` folders if it asks.
4. Ask Claude Code: “Read CLAUDE.md and SPEC.md, then start Phase 0.”
5. Create the three private vault repos from `vault-templates/` when Phase 0 calls for them.
6. Generate each client's account-level instructions with `uv run pv-memory instructions <core store> --client <name>`.

## Layout

See the repo map in `CLAUDE.md`.
