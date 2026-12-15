# Changelog

All notable changes to this project are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

First public version. pv-memory is early: interfaces may change before 1.0, and forgetting,
purge and consolidation (Phases 3 and 4 in [SPEC.md](SPEC.md)) are not built yet.

### Added

- Obsidian backend behind a pluggable storage port, in files, git and encrypted (Fit-compatible)
  sync modes, with a conformance suite and vault templates.
- Index, change feed and recall with authority routing: domain servers stay authoritative,
  and current recall abstains rather than guesses.
- MCP server (tools v1) with read and write tools, a write-ahead log and a single flusher that
  writes attributed changesets.
- Rules engine for every gate: secret scrubber, instruction-pattern detector, quote checks,
  scopes, quarantine and the conflict queue.
- Bearer tokens with per-token client allow lists.
- Configuration by conversation (the `onboarding` prompt), and generated account-level
  instructions for each client.
- `_inbox/` notes: written in the notes app, reviewed in the client, and ingested as
  first-party claims on approval.
- Claude Code plugin with the pv-memory skill and SessionStart and Stop hooks, and a guide
  to connecting clients read-only or read-write by scope ([docs/clients.md](docs/clients.md)).
- Container image for linux/amd64 and linux/arm64, published to `ghcr.io/happycynic/pv-memory`
  with an SBOM and build provenance.
