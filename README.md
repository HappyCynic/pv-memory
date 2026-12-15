# pv-memory

[![CI](https://github.com/HappyCynic/pv-memory/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/HappyCynic/pv-memory/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)

A memory system for LLM agents that forgets well. A notes app the user owns is the system of record, behind a pluggable storage port; Obsidian vaults are the first backend, synced by an outside service, through Git, or through Git encrypted in the Fit plugin's format, and Notion, Joplin, Logseq, OneNote, Anytype and AppFlowy are candidates. One MCP server exposes memory to Claude, ChatGPT, Gemini, Muse, Claude Code and other clients, and any existing MCP servers stay authoritative for their own domains. pv-memory is a community project: it runs as a Docker container on any host, and each deployment keeps its own infrastructure in its own repo.

> **Status:** early. The read and write paths work (Phases 0 to 2 in [`SPEC.md`](SPEC.md)); forgetting and purge (Phase 3) and consolidation (Phase 4) are not built yet, so don't store anything you would need to delete reliably. Interfaces may change before 1.0.
>
> Not affiliated with or endorsed by Obsidian, Anthropic, OpenAI, Google or any other product named here.

- **Deploy:** [`docs/quick-start.md`](docs/quick-start.md), then configure memory by conversation through the `onboarding` prompt
- **Connect clients:** [`docs/clients.md`](docs/clients.md) (Claude, Claude Code and the Claude Code plugin)
- **Design:** [`docs/design/pv-memory-design.md`](docs/design/pv-memory-design.md)
- **Runbook:** [`SPEC.md`](SPEC.md), five phases with measurable gates
- **Decisions:** [`docs/decisions/README.md`](docs/decisions/README.md)
- **Security:** [`SECURITY.md`](SECURITY.md), including the threat model
- **Credits:** design lineage section of the design doc, plus [`docs/lineage.md`](docs/lineage.md)

## Develop

pv-memory is built spec-first with [OpenSpec](https://github.com/Fission-AI/OpenSpec), mostly by Claude Code working to [`CLAUDE.md`](CLAUDE.md). See [`CONTRIBUTING.md`](CONTRIBUTING.md) for the setup, checks and how a change is made.

1. Open the repo in its dev container (`.devcontainer/`), or install the prerequisites yourself: Python 3.12, [uv](https://docs.astral.sh/uv/), Docker, Node (for the OpenSpec CLI and MCP Inspector) and Claude Code.
2. `uv sync`, then `uv run pytest -q`.
3. In Claude Code, `/opsx:apply <change>` implements a change in `openspec/changes/`, and `/opsx:propose` starts the next one in `SPEC.md`'s order.

## Layout

See the repo map in [`CLAUDE.md`](CLAUDE.md).

## License

[Apache License 2.0](LICENSE). Copyright 2026 Happy Cynic Software LLC; see [`NOTICE`](NOTICE).
